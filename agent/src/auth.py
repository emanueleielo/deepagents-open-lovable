"""Request gate for the LangGraph server (wired via langgraph.json "auth").

`langgraph dev` ships with no authentication and `Access-Control-Allow-Origin: *`,
and it accepts JSON bodies sent as text/plain. Any web page open in the
developer's browser could therefore create threads and runs on
localhost:2024 - spending the Anthropic key, reading thread state, and
reaching build_app, which runs npm on the host.

Browsers always attach an Origin header to cross-origin POST/PUT/PATCH/DELETE
requests, so rejecting unknown origins blocks those drive-by requests while
leaving the GUI, the Vite proxy, curl and SDK clients (no Origin) working.

This is not user authentication. Put real auth in front of the server
before exposing it beyond localhost.

Extra origins (e.g. a GUI served on another port) can be allowed with a
comma-separated LANGGRAPH_ALLOWED_ORIGINS environment variable.
"""

from __future__ import annotations

import os

from langgraph_sdk import Auth

DEFAULT_ALLOWED_ORIGINS = frozenset(
    {
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        # LangGraph Studio, mentioned in CLAUDE.md for debugging.
        "https://smith.langchain.com",
    }
)

auth = Auth()


def allowed_origins() -> frozenset[str]:
    extra = os.environ.get("LANGGRAPH_ALLOWED_ORIGINS", "")
    return DEFAULT_ALLOWED_ORIGINS | {
        o.strip().rstrip("/") for o in extra.split(",") if o.strip()
    }


def is_origin_allowed(origin: str | None) -> bool:
    """Requests without an Origin header come from non-browser clients."""
    if origin is None:
        return True
    return origin.rstrip("/") in allowed_origins()


def _header(headers: dict, name: str) -> str | None:
    value = headers.get(name.encode()) if name.encode() in headers else headers.get(name)
    if isinstance(value, bytes):
        return value.decode("latin-1")
    return value


@auth.authenticate
async def authenticate(headers: dict) -> Auth.types.MinimalUserDict:
    origin = _header(headers, "origin")
    if not is_origin_allowed(origin):
        raise Auth.exceptions.HTTPException(
            status_code=403, detail=f"Origin {origin!r} is not allowed"
        )
    return {"identity": "local-user"}
