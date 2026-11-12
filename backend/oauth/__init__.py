"""OAuth 2.1 authorization server for the MCP endpoint.

What lets claude.ai, Claude Desktop and ChatGPT add StockAI as a custom
connector: they discover this server from the MCP endpoint's 401, register
themselves (RFC 7591), send the person to /autorizar to approve, and trade the
one-time code for an access token. That token is then accepted wherever an
`sk_live_*` key is accepted, with the same semantics (`backend/auth/guards.py`).

`service.py` owns the database side; `backend/api/v1/oauth.py` the HTTP side.
"""
