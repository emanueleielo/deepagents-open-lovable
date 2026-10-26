"""Origin gate for the LangGraph server (src/auth.py)."""

import asyncio

import pytest
from langgraph_sdk import Auth

from src.auth import authenticate, is_origin_allowed


@pytest.mark.parametrize(
    "origin", [None, "http://localhost:5173", "http://127.0.0.1:5173/"]
)
def test_gui_and_non_browser_clients_are_allowed(origin):
    assert is_origin_allowed(origin)


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "http://localhost:5174", "null"]
)
def test_other_browser_origins_are_rejected(origin):
    assert not is_origin_allowed(origin)


def test_extra_origins_from_env(monkeypatch):
    monkeypatch.setenv("LANGGRAPH_ALLOWED_ORIGINS", "http://localhost:3000, https://ui.example/")
    assert is_origin_allowed("http://localhost:3000")
    assert is_origin_allowed("https://ui.example")


def test_authenticate_rejects_cross_site_request():
    with pytest.raises(Auth.exceptions.HTTPException) as exc:
        asyncio.run(authenticate(headers={b"origin": b"https://evil.example"}))
    assert exc.value.status_code == 403


def test_authenticate_accepts_gui_request():
    user = asyncio.run(authenticate(headers={b"origin": b"http://localhost:5173"}))
    assert user["identity"]
