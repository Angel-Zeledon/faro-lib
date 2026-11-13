"""Channel adapters: the same answer, shaped for where it is read.

A channel contributes two things and nothing else:

  * `style` — one paragraph of prompt text telling the model how to write for
    this surface (English, like every prompt);
  * `format(text)` — a deterministic post-pass over the model's answer, so a
    model that ignores the style instruction still cannot ship a markdown table
    to a phone.

The core never branches on the channel name. Adding a surface (email digest,
MCP `ask` tool, a future integration) is one class here plus one entry in
`CHANNELS`; the data, the tools, the persona and the grounding guard are shared.

Wired: "web" (the chat panel), "whatsapp" (the bot) and "voice" (voice mode's
spoken answers, `POST /voice/ask`).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from backend.assistant.links import APP_SCREENS

# The app screens the assistant may point at (core.DEEP_LINKS: every navItems
# screen, links.APP_SCREENS); app routes are deliberately Spanish (CLAUDE.md).
APP_PATHS = tuple(p.strip("/") for p in APP_SCREENS)


@dataclass(frozen=True)
class Channel:
    name: str
    style: str
    # Characters the formatted reply may take. None: no hard cap.
    max_chars: int | None = None
    # Where relative deep links (`/compras`) point. Empty: keep them relative.
    link_base: str = ""
    # The model's output cap per call. Output length is most of a call's wall
    # time; the shorter the surface, the smaller the cap.
    max_output_tokens: int = 600
    # The answer's language, for channels whose post-pass writes words of its
    # own (voice says a screen's NAME instead of its path).
    language: str = "es"

    def format(self, text: str) -> str:
        return (text or "").strip()

    def with_note(self, text: str, note: str) -> str:
        """`text` (already formatted) followed by a notice the core adds after
        formatting: the grounding guard's "could not verify" line."""
        return f"{text}\n\n{note}"


class WebChannel(Channel):
    """The /asistente screen renders a markdown subset (bold, bullets, headings).
    Relative links stay relative: the browser is already inside the app."""

    def format(self, text: str) -> str:
        text = (text or "").strip()
        # Tables are not rendered by the screen's markdown-lite: flatten a
        # table row into a bullet rather than print pipes.
        lines = []
        for line in text.splitlines():
            s = line.strip()
            if re.fullmatch(r"\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?", s):
                continue
            if s.startswith("|") and s.endswith("|"):
                cells = [c.strip() for c in s.strip("|").split("|")]
                line = "- " + " · ".join(c for c in cells if c)
            lines.append(line)
        return "\n".join(lines).strip()


class WhatsAppChannel(Channel):
    """A phone screen: short, plain, WhatsApp's own *bold*, absolute links."""

    def format(self, text: str) -> str:
        text = (text or "").strip()
        # [label](/path) -> "label: https://app/path"
        def _link(m: re.Match) -> str:
            label, href = m.group(1), m.group(2)
            if href.startswith("/") and self.link_base:
                href = self.link_base.rstrip("/") + href
            return f"{label}: {href}"
        text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", _link, text)
        # A bare app path ("revisa /compras") is not tappable on a phone.
        if self.link_base:
            base = self.link_base.rstrip("/")
            text = re.sub(r"(?<![\w/.:])(/(?:" + "|".join(APP_PATHS) + r"))\b",
                          lambda m: base + m.group(1), text)
        text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)           # **bold** -> *bold*
        text = re.sub(r"^\s*#{1,6}\s*(.+)$", r"*\1*", text, flags=re.M)
        text = re.sub(r"^\s*[-*]\s+", "• ", text, flags=re.M)
        text = re.sub(r"`([^`]*)`", r"\1", text)
        out = []
        for line in text.splitlines():
            s = line.strip()
            if s and "-" in s and re.fullmatch(r"\|?[\s:|-]+\|?", s):
                continue                                         # table separator row
            if s.startswith("|") and s.endswith("|"):
                line = "• " + " · ".join(c.strip() for c in s.strip("|").split("|") if c.strip())
            out.append(line)
        text = "\n".join(out)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
        if self.max_chars and len(text) > self.max_chars:
            cut = text[: self.max_chars]
            nl = cut.rfind("\n")
            text = (cut[:nl] if nl > self.max_chars * 0.5 else cut).rstrip() + "\n…"
        return text



# ── Voice ─────────────────────────────────────────────────────────────────────

# Same number as contract.ts MAX_SPOKEN_ANSWER_CHARS: about 40 seconds of speech.
MAX_SPOKEN_ANSWER_CHARS = 600

VOICE_STYLE = (
    "Your answer will be SPOKEN aloud by a speech synthesiser, not read. Write 1 to 3 short "
    "sentences of plain prose: the direct answer first, then at most one reason or next step. "
    "No markdown, no lists, no bullets, no tables, no headings, no links, no URLs, no screen "
    "paths, no emoji, no symbols a voice would read out. Round figures and name the unit and "
    "the currency in words, the figure itself in digits ('unos 1 200 colones', 'about 40 "
    "units'). "
    "Write every figure, count included, in digits ('2 orders', '39 500 colones'), never "
    "spelled out in words: the voice reads digits, and each figure is checked against the data. "
    "Name at most 3 products. If the data does not answer the question, say so in one "
    "sentence and suggest the screen by its NAME in the user's language (Purchasing Panel, "
    "Orders, Inventory, Suppliers, Forecasts, My sales, Impact, History, Forecast vs. reality, "
    "Data sources, Demand plan, Billing), never its path. "
    "Keep it under about 60 words: the voice stops at 600 characters. "
    "Never a bare number: say what each figure is and its unit ('40 units left, about 2 "
    "weeks of cover', 'it gets 82% right'). Say a product by its name only, without its SKU "
    "code or brackets (add the code only when two products share the name), and say dates "
    "the way people say them ('on 14 November'), never 2026-11-14. "
    "A screen's name is never the answer on its own: say the answer first, then where to see "
    "more. For a how-to, say the button to press by its exact label. "
    # Measured on production's model (2026-11-12): "how many orders are late",
    # "how much money is in overstock", "who sells it" were answered right from
    # the summary with no tool, so the answer had no "take me there" link.
    "Every answer about the account's data comes from a tool you call in this turn (see "
    "WHICH TOOL), even when the ACCOUNT DATA already shows the figure, a count or a total "
    "included: after you speak, the "
    "app offers to open the screen of the tool you called, and an answer taken from the "
    "summary alone has no screen to open."
)

# Stops at a closing bracket or quote, so "(see https://x)" loses the URL, not the ")".
_URL = re.compile(r"""(?:https?://|www\.)[^\s)\]>"']+""", re.I)
# A bare app path: "/compras", "/pronosticos/ABC-1". Not "km/h" or "y/o" (a word
# character before the slash).
_APP_PATH = re.compile(r"(?<![\w/.:])/([a-z][a-z0-9-]*)(?:/[\w%.-]+)*/?", re.I)
_MD_IMAGE_OR_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
# "Aceite 900 ml [SKU-024]": the written answers' code-in-brackets convention.
# Read aloud it is "bracket, S K U, zero two four"; the name is what a person
# says. Only a bracketed token with a digit and no spaces (a code) goes.
_BRACKET_CODE = re.compile(r"\s*\[(?=[^\]]*\d)[A-Za-z0-9._/#-]{1,40}\]")
_FENCE = re.compile(r"^\s*```.*$", re.M)
_TABLE_SEPARATOR = re.compile(r"\s*\|?[\s:|-]*-[\s:|-]*\|?\s*")
_LINE_MARKER = re.compile(r"^\s*(?:#{1,6}\s*|>\s*|[-*+•·]\s+|\d{1,2}[.)]\s+)+")
_EMPHASIS = (
    re.compile(r"\*\*(.+?)\*\*"),
    re.compile(r"(?<!\w)__(.+?)__(?!\w)"),
    re.compile(r"\*(.+?)\*"),
    re.compile(r"(?<!\w)_(.+?)_(?!\w)"),
    re.compile(r"~~(.+?)~~"),
    re.compile(r"`([^`]*)`"),
)
# Pictographs, dingbats, arrows, flags, keycaps and the joiners that glue them.
_EMOJI = re.compile(
    "[\U0001F000-\U0001FAFF☀-➿⬀-⯿"
    "←-⇿⌀-⏿︎️‍⃣]+")
_SENTENCE_END = ".!?…"


def _sentence(line: str) -> str:
    """One line read as one sentence: it gets a full stop if it has no ending."""
    line = line.strip()
    if line and line[-1] not in _SENTENCE_END + ":;,":
        line += "."
    return line


class VoiceChannel(Channel):
    """Text made to be heard: plain sentences, no markup, no URLs, screens by
    name, at most `max_chars`.

    `format` is deterministic and idempotent, so the voice endpoint runs it again
    over whatever the core returned and gets the same text."""

    def _screen_name(self, m: re.Match) -> str:
        from backend.assistant import app_map
        from backend.notifications.locale import render
        slug = m.group(1).lower()
        if slug not in APP_PATHS:
            return ""
        try:
            return render(self.language, f"screen_name_{slug}")
        except KeyError:
            return app_map.screen_name(f"/{slug}", self.language) or ""

    def _clean(self, text: str) -> str:
        text = _MD_IMAGE_OR_LINK.sub(r"\1", text or "")
        text = _BRACKET_CODE.sub("", text)
        text = _URL.sub("", text)
        text = _APP_PATH.sub(self._screen_name, text)
        text = _FENCE.sub("", text)
        sentences = []
        for line in text.splitlines():
            if "-" in line and _TABLE_SEPARATOR.fullmatch(line):
                continue
            s = line.strip()
            if s.startswith("|") or s.endswith("|"):
                s = ", ".join(c.strip() for c in s.strip("|").split("|") if c.strip())
            s = _LINE_MARKER.sub("", s)
            for pattern in _EMPHASIS:
                s = pattern.sub(r"\1", s)
            s = s.replace("*", "")
            s = _EMOJI.sub("", s)
            s = s.replace(" — ", ", ").replace(" – ", ", ")
            s = re.sub(r"\(\s*\)", "", s)
            s = " ".join(s.split())
            s = re.sub(r"\s+([.,;:!?…)])", r"\1", s)
            s = re.sub(r"([(¿¡])\s+", r"\1", s)
            if s.strip(" .,;:"):
                sentences.append(_sentence(s))
        return " ".join(sentences)

    @staticmethod
    def _cap(text: str, limit: int) -> str:
        """At most `limit` characters: cut after a whole sentence when one ends
        in the last 60% of the window, otherwise at a word, ending in '…'."""
        if limit <= 0:
            return ""
        if len(text) <= limit:
            return text
        ends = [i for i in range(limit) if text[i] in _SENTENCE_END and text[i + 1] == " "]
        if ends and ends[-1] + 1 >= limit * 0.4:
            return text[: ends[-1] + 1]
        cut = text[: limit - 1]
        space = cut.rfind(" ")
        if space > 0:
            cut = cut[:space]
        return cut.rstrip(" ,;:") + "…"

    def format(self, text: str) -> str:
        return self._cap(self._clean(text), self.max_chars or MAX_SPOKEN_ANSWER_CHARS)

    def with_note(self, text: str, note: str) -> str:
        """The note is never the part that gets cut: it says a figure could not
        be verified, so the answer makes room for it."""
        limit = self.max_chars or MAX_SPOKEN_ANSWER_CHARS
        note = self._cap(self._clean(note), limit)
        body = self._cap(text, max(0, limit - len(note) - 1))
        return f"{body} {note}".strip()


def _frontend_url() -> str:
    # Environment-only by design (CLAUDE.md, Configuration): read off settings.
    from backend.config import settings
    return (getattr(settings, "frontend_url", "") or "").strip()


def get_channel(name: str, language: str = "es") -> Channel:
    name = (name or "web").lower()
    if name == "voice":
        return VoiceChannel(name="voice", style=VOICE_STYLE, max_chars=MAX_SPOKEN_ANSWER_CHARS,
                            max_output_tokens=300, language=language)
    if name == "whatsapp":
        return WhatsAppChannel(
            name="whatsapp",
            style=("You are writing a WhatsApp message read on a phone. Plain text, at most "
                   "6 short lines, no headings, no tables, no markdown links — write the "
                   "screen path (for example /compras) when you point somewhere. Lists use "
                   "'• '. One emoji at most."),
            # Twilio refuses a WhatsApp body over 1,600 characters.
            max_chars=1200,
            link_base=_frontend_url(),
            max_output_tokens=300,
            language=language,
        )
    return WebChannel(
        name="web",
        style=("You are writing in the StockAI web app's chat panel, which renders a markdown "
               "subset: **bold**, bullet lists and ### headings (no tables). Keep it short: a "
               "direct answer first, then at most 6 bullets. Link screens as markdown, e.g. "
               "[Compras](/compras)."),
        language=language,
    )


CHANNELS = ("web", "whatsapp", "voice")
