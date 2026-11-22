"""Which SQL a customer database connection is allowed to run.

A SQL data source points StockAI at the customer's own production database.
Whatever text reaches it runs with the credentials the customer gave us, so
the text is checked here BEFORE a connection is opened, and the connection is
then opened read-only where the driver allows it (`service._readonly_session`).
Neither layer is trusted alone: this check is a parser, not a proof, and a
read-only transaction does not exist on every engine.

The check is an ALLOW-list on the shape of the statement, then a deny-list on
what may appear inside it:

1. Exactly one statement. A trailing ``;`` is tolerated; any other ``;`` is
   refused (psycopg2 runs every statement of a string, ``COMMIT`` included).
2. The statement starts with ``SELECT`` or ``WITH`` (optionally after ``(``).
3. No keyword that writes, changes the session or the transaction, or calls a
   procedure — anywhere, not only at the start: Postgres runs a ``DELETE``
   inside a CTE, ``SELECT ... INTO`` creates a table, and SQL Server runs a
   batch of statements with no ``;`` between them at all.
4. No function known to write, read the server's files, reach another server
   or execute a string as SQL.
5. Any construct whose boundaries differ between engines (dollar quoting,
   backslash escapes, MySQL executable comments, Oracle q-quotes) is refused
   rather than guessed at — a guess is how a string on one engine becomes code
   on another.

Words inside string literals, quoted identifiers and comments are not
keywords, so ``WHERE note = 'delete me'`` and a column named ``"update"`` pass.
An unquoted column that collides with a refused word (``set``) must be quoted;
the error names the word so the user knows which.

A quoted identifier is still a NAME, though: ``"pg_sleep"(1)`` calls
pg_sleep, and ``"DBMS_XMLGEN"."GETXML"(...)`` calls the Oracle package. So the
function deny-list (rule 4) is checked against names as written inside double
quotes, backticks (MySQL) and brackets (SQL Server), case-insensitively —
quoting a refused function does not un-refuse it. Postgres ``U&"..."``
identifiers spell a name with escapes (``U&"pg\\005fsleep"``) and are refused
outright, like every other construct this check would have to decode.
"""

from __future__ import annotations

import hashlib
import re

from backend.errors import AppError

MAX_SQL_CHARS = 100_000

_REJECTED = 400

# Words refused on every engine, matched as whole words outside literals,
# quoted identifiers and comments, case-insensitively. Only words that can
# appear INSIDE a single statement need to be here — the statement itself must
# start with SELECT/WITH — so a column named `comment` or `load` still works.
FORBIDDEN_KEYWORDS = frozenset({
    # data and schema changes (a Postgres CTE may hold a DELETE; SELECT ... INTO
    # creates a table on SQL Server and Postgres, writes a file on MySQL)
    "INSERT", "UPDATE", "DELETE", "MERGE", "UPSERT", "TRUNCATE", "INTO",
    "CREATE", "ALTER", "DROP", "GRANT", "REVOKE",
    # transactions
    "BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT",
    # procedures and dynamic SQL
    "CALL", "EXEC", "EXECUTE",
    # SQL Server: a whole other query or another server
    "OPENROWSET", "OPENQUERY", "OPENDATASOURCE",
})

# SQL Server runs a BATCH: `SELECT 1 DROP TABLE t` is two statements with no
# ';' between them, so every statement keyword T-SQL has must be refused there.
# (Postgres, MySQL and Oracle need the ';' that is already refused.)
FORBIDDEN_KEYWORDS_MSSQL = frozenset({
    "SET", "DECLARE", "USE", "DENY", "SAVE", "SHUTDOWN", "KILL", "DBCC",
    "BACKUP", "RESTORE", "BULK", "RECONFIGURE", "WAITFOR", "CHECKPOINT",
    "WRITETEXT", "UPDATETEXT", "OPENXML", "ENABLE", "DISABLE", "GOTO",
})

# Row-lock clauses: a read that takes locks can stall the customer's ERP.
# (FOR UPDATE is already caught by UPDATE.)
_LOCK_CLAUSE = re.compile(
    r"\bFOR\s+(?:KEY\s+)?SHARE\b|\bLOCK\s+IN\s+SHARE\s+MODE\b|\bWITH\s*\(\s*(?:UPDLOCK|XLOCK|TABLOCKX?|HOLDLOCK)\b",
    re.IGNORECASE,
)

# Function names (exact, case-insensitive) that write, read server files, run
# a string as SQL, or reach outside the database.
FORBIDDEN_FUNCTIONS = frozenset({
    # Postgres
    "SET_CONFIG", "NEXTVAL", "SETVAL", "QUERY_TO_XML", "QUERY_TO_XMLSCHEMA",
    "QUERY_TO_XML_AND_XMLSCHEMA", "CURSOR_TO_XML", "CURSOR_TO_XMLSCHEMA",
    "LO_IMPORT", "LO_EXPORT", "LO_UNLINK", "LO_CREATE", "LO_FROM_BYTEA", "LO_PUT",
    "TXID_CURRENT", "PG_CURRENT_XACT_ID",
    # Postgres: ts_stat and ts_rewrite(tsquery, text) run their text argument
    # as a query; pg_notify writes to every listener.
    "TS_STAT", "TS_REWRITE", "PG_NOTIFY",
    # MySQL (sys_exec / sys_eval: the lib_mysqludf_sys shell UDFs)
    "LOAD_FILE", "GET_LOCK", "RELEASE_LOCK", "RELEASE_ALL_LOCKS", "BENCHMARK",
    "SLEEP", "MASTER_POS_WAIT", "SOURCE_POS_WAIT", "WAIT_FOR_EXECUTED_GTID_SET",
    "SYS_EXEC", "SYS_EVAL",
    # SQL Server: functions that read files on the server
    "XP_CMDSHELL", "FN_XE_FILE_TARGET_READ_FILE", "FN_GET_AUDIT_FILE", "FN_TRACE_GETTABLE",
    # Oracle: URI types fetch an arbitrary URL from the database server
    "HTTPURITYPE", "DBURITYPE", "XDBURITYPE", "URIFACTORY",
})

# Function-name PREFIXES refused (exact names would miss the family).
FORBIDDEN_FUNCTION_PREFIXES = (
    "DBLINK",                 # Postgres: a second connection, outside our read-only transaction
    "PG_TERMINATE", "PG_CANCEL", "PG_RELOAD", "PG_ROTATE", "PG_SWITCH",
    "PG_PROMOTE", "PG_CREATE_", "PG_DROP_", "PG_LOGICAL_", "PG_REPLICATION_",
    "PG_READ_", "PG_LS_", "PG_STAT_FILE", "PG_FILE_", "PG_ADVISORY",
    "PG_START_BACKUP", "PG_STOP_BACKUP", "PG_BACKUP_", "PG_SLEEP",
    "PG_WAL_REPLAY_", "PG_IMPORT_", "PG_EXPORT_",
    "PG_TRY_ADVISORY", "PG_STAT_RESET", "PG_LOG_",
    "LO_",                    # Postgres large objects
    "DBMS_", "UTL_",          # Oracle packages (dbms_xmlgen runs a string as SQL)
    "XP_", "SP_",             # SQL Server extended / system procedures
)

ALLOWED_FIRST_KEYWORDS = ("SELECT", "WITH")

_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_$#@]*")
# One part of a (possibly dotted) name: a bare word, or the placeholder that
# `_names_view` puts where a quoted identifier was. NUL never reaches here (it
# is refused up front), so it cannot collide with user text.
_NAME_PART = r"(?:(?<![A-Za-z0-9_$#@])[A-Za-z_][A-Za-z0-9_$#@]*|\x00\d+\x00)"
_FUNCTION_CALL = re.compile(rf"({_NAME_PART}(?:\s*\.\s*{_NAME_PART})*)\s*\(")
_PLACEHOLDER = re.compile(r"\x00(\d+)\x00")


def _reject(code: str, message: str, **params) -> AppError:
    return AppError(code, message, status_code=_REJECTED, params=params)


def _unsupported(construct: str) -> AppError:
    return _reject(
        "sql_unsupported_syntax",
        f"The query uses {construct!r}, which is not accepted on a data-source "
        "query. Rewrite it without that construct.",
        construct=construct,
    )


def _mask(sql: str, engine: str, idents: list[tuple[int, int, str]] | None = None) -> str:
    """Return `sql` with every literal, quoted identifier and comment replaced
    by spaces, so what remains is only code. Raises on anything ambiguous.

    Lengths are preserved (a masked span becomes spaces), so a comment can
    never glue two halves of a word together: ``DEL/**/ETE`` stays two words,
    exactly as the database reads it.

    When `idents` is given, every quoted identifier is appended to it as
    ``(start, end, name)`` — the span it occupied and the name it spells,
    doubled closing quotes undone — so the function scan can see it.
    """
    out: list[str] = []
    i, n = 0, len(sql)
    # Brackets and backticks quote identifiers only on the engines that say so;
    # elsewhere their content is scanned as code (the conservative reading).
    bracket_quotes = engine == "mssql"
    backtick_quotes = engine == "mysql"

    while i < n:
        ch = sql[i]
        nxt = sql[i + 1] if i + 1 < n else ""

        # -- comment: only when followed by whitespace or end. MySQL needs the
        # space; Postgres does not. Not treating "--x" as a comment means we
        # scan MORE text than Postgres runs, never less.
        if ch == "-" and nxt == "-" and (i + 2 >= n or sql[i + 2] in " \t\r\n"):
            end = sql.find("\n", i)
            end = n if end == -1 else end
            out.append(" " * (end - i))
            i = end
            continue

        if ch == "/" and nxt == "*":
            if i + 2 < n and sql[i + 2] in "!+":
                # /*! ... */ is EXECUTED by MySQL; /*+ ... */ is a hint.
                raise _unsupported("/*" + sql[i + 2])
            end = sql.find("*/", i + 2)
            if end == -1:
                raise _unsupported("/*")
            inner = sql[i + 2:end]
            if "/*" in inner:
                # Postgres nests block comments; MySQL does not. Refuse.
                raise _unsupported("/* /*")
            out.append(" " * (end + 2 - i))
            i = end + 2
            continue

        if ch == "#" and engine == "mysql":
            raise _unsupported("#")

        if ch == "$":
            # Postgres dollar quoting ($$...$$ or $tag$...$tag$): its body
            # would be scanned as code here and as a string there.
            # Inside an identifier ("v$session", "a$b$") a '$' is just a
            # character on every engine, Postgres included.
            prev = sql[i - 1] if i > 0 else ""
            in_identifier = prev.isalnum() or prev in "_$#@"
            m = None if in_identifier else re.match(r"\$[A-Za-z_][A-Za-z_0-9]*\$|\$\$", sql[i:i + 66])
            if m:
                raise _unsupported(m.group(0))
            out.append(ch)
            i += 1
            continue

        if ch == "'":
            # Oracle q'[...]' / nq'[...]' strings end at "]'", not at the
            # first quote: refuse the prefix instead of guessing the end.
            prefix = re.search(r"(?:^|[^A-Za-z0-9_$#@])([nN]?[qQ])$", sql[max(0, i - 3):i])
            if prefix:
                raise _unsupported(prefix.group(1) + "'")
            j = i + 1
            while True:
                if j >= n:
                    raise _unsupported("'")
                if sql[j] == "\\":
                    # MySQL and Postgres E'' strings escape with a backslash;
                    # standard strings do not. The two readings end the string
                    # at different places, so refuse.
                    raise _unsupported("\\")
                if sql[j] == "'":
                    if j + 1 < n and sql[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            out.append(" " * (j + 1 - i))
            i = j + 1
            continue

        closing = None
        if ch == '"':
            closing = '"'
        elif ch == "[" and bracket_quotes:
            closing = "]"
        elif ch == "`" and backtick_quotes:
            closing = "`"
        if closing == '"' and i >= 2 and sql[i - 1] == "&" and sql[i - 2] in "uU":
            before = sql[i - 3] if i >= 3 else ""
            if not (before.isalnum() or before in "_$#@"):
                # Postgres U&"..." spells the name with escapes (and UESCAPE
                # picks any escape character): refuse rather than decode.
                raise _unsupported('U&"')
        if closing:
            j = i + 1
            while True:
                if j >= n:
                    raise _unsupported(ch)
                if sql[j] == "\\" and engine == "mysql":
                    raise _unsupported("\\")
                if sql[j] == closing:
                    if j + 1 < n and sql[j + 1] == closing:
                        j += 2
                        continue
                    break
                j += 1
            if idents is not None:
                idents.append((i, j + 1, sql[i + 1:j].replace(closing * 2, closing)))
            out.append(" " * (j + 1 - i))
            i = j + 1
            continue

        if ch == "`":
            raise _unsupported("`")

        out.append(ch)
        i += 1
    return "".join(out)


def validate_read_only_sql(sql: str, engine: str = "postgresql") -> str:
    """Return the single read-only statement in `sql`, trailing ``;`` removed,
    or raise an ``AppError`` naming what was refused.

    The returned text is what must be sent to the database — never the
    original, which may carry the trailing semicolon.
    """
    if sql is None:
        raise _reject("sql_not_a_select", "The query is empty.", keyword="")
    if "\x00" in sql:
        raise _unsupported("NUL")
    if len(sql) > MAX_SQL_CHARS:
        raise _reject(
            "sql_too_long",
            f"The query is longer than {MAX_SQL_CHARS} characters.",
            max_chars=MAX_SQL_CHARS,
        )

    statement = sql.strip()
    idents: list[tuple[int, int, str]] = []
    masked = _mask(statement, engine, idents)

    # One trailing semicolon (plus whitespace) is the usual way to end a query;
    # anything after it, or any semicolon before it, is a second statement.
    code = masked.rstrip()
    if code.endswith(";"):
        cut = len(code) - 1
        code = code[:cut].rstrip()
        statement = statement[:cut].rstrip()
        masked = masked[:cut]
    if ";" in code:
        raise _reject(
            "sql_multiple_statements",
            "Only one statement can run at a time. Remove the extra ';'.",
        )

    words = [m.group(0) for m in _WORD.finditer(code)]
    first_code = code.lstrip("( \t\r\n")
    first = _WORD.match(first_code)
    first_word = first.group(0).upper() if first else ""
    if first_word not in ALLOWED_FIRST_KEYWORDS:
        raise _reject(
            "sql_not_a_select",
            "Only a SELECT query (optionally starting with WITH) can run on a "
            "data source.",
            keyword=first_word or first_code[:20],
        )

    forbidden = FORBIDDEN_KEYWORDS | (FORBIDDEN_KEYWORDS_MSSQL if engine == "mssql" else frozenset())
    for word in words:
        upper = word.upper()
        if upper in forbidden:
            raise _reject(
                "sql_forbidden_keyword",
                f"The query contains {upper}, which can change data or the "
                "session. Only reads are allowed. If it is a column name, put "
                "it in double quotes.",
                keyword=upper,
            )

    lock = _LOCK_CLAUSE.search(code)
    if lock:
        clause = " ".join(lock.group(0).split()).upper()
        raise _reject(
            "sql_forbidden_keyword",
            f"The query contains {clause}, which locks rows. Only plain reads "
            "are allowed.",
            keyword=clause,
        )

    # Function names are judged on a view of the code where every quoted
    # identifier is a placeholder for the name it spells: `"pg_sleep"(1)` is a
    # call to pg_sleep, and blanking it (as `code` does) would hide the call.
    names_view, quoted_names = _names_view(code, idents)
    for match in _FUNCTION_CALL.finditer(names_view):
        # Check every dotted part: schema.function and package.function
        # (Oracle dbms_xmlgen.getxml) both have to be caught.
        for part in _name_parts(match.group(1), quoted_names):
            if part in FORBIDDEN_FUNCTIONS or part.startswith(FORBIDDEN_FUNCTION_PREFIXES):
                raise _reject(
                    "sql_forbidden_function",
                    f"The query calls {part.lower()}, which is not allowed on a "
                    "data-source query.",
                    function=part.lower(),
                )

    # Package-qualified references without parentheses (Oracle allows a
    # parameterless call with no "()") still name a refused family. A quoted
    # name counts when it qualifies something (`"DBMS_RANDOM"."VALUE"`); a
    # quoted column that merely shares the name (`"dblink"`) stays a column.
    qualifiers = [quoted_names[int(m.group(1))]
                  for m in re.finditer(r"\x00(\d+)\x00(?=\s*\.)", names_view)]
    for word in [*words, *qualifiers]:
        upper = word.strip().upper()
        if upper.startswith(("DBMS_", "UTL_", "DBLINK")):
            raise _reject(
                "sql_forbidden_function",
                f"The query references {upper.lower()}, which is not allowed on "
                "a data-source query.",
                function=upper.lower(),
            )

    return statement


def _names_view(code: str, idents: list[tuple[int, int, str]]) -> tuple[str, list[str]]:
    """`code` with each quoted identifier inside it replaced by a placeholder
    ``\\x00<n>\\x00``, plus the list of names the placeholders stand for.

    `code` is the masked statement, possibly cut short by the trailing-``;``
    removal, so identifiers past its end are dropped."""
    parts: list[str] = []
    names: list[str] = []
    pos = 0
    for start, end, name in idents:
        if end > len(code):
            break
        parts.append(code[pos:start])
        parts.append(f"\x00{len(names)}\x00")
        names.append(name)
        pos = end
    parts.append(code[pos:])
    return "".join(parts), names


def _name_parts(dotted: str, quoted_names: list[str]) -> list[str]:
    """The upper-cased parts of a matched (possibly dotted) name, each
    placeholder replaced by the quoted name it stands for. A quoted name that
    itself holds a dot is split too — refusing more is the safe direction."""
    out: list[str] = []
    for raw in re.sub(r"\s+", "", dotted).split("."):
        m = _PLACEHOLDER.fullmatch(raw)
        text = quoted_names[int(m.group(1))] if m else raw
        out.extend(piece.strip().upper() for piece in text.split("."))
    return out


def statement_hash(sql: str) -> str:
    """Short, stable fingerprint of a statement for the audit trail — the trail
    says WHICH query ran without storing a query that may name customers."""
    normalized = " ".join((sql or "").split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]
