"""SSRF guard for the model-driven http_request / fetch_url tools."""

import socket

import pytest
import requests

from src import tools


def _fake_resolver(mapping):
    def getaddrinfo(host, port, *args, **kwargs):
        ip = mapping.get(host, host)
        family = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (ip, port))]

    return getaddrinfo


class _FakeResponse(requests.Response):
    def __init__(self, url, status=200, body=b"", headers=None):
        super().__init__()
        self.url = url
        self.status_code = status
        self.headers.update(headers or {})
        self.encoding = "utf-8"
        self._body = body

    def close(self):
        pass

    def iter_content(self, chunk_size=1, decode_unicode=False):
        for i in range(0, len(self._body), chunk_size):
            yield self._body[i : i + chunk_size]


@pytest.fixture
def network(monkeypatch):
    """Fake DNS + HTTP; records every URL actually contacted."""
    monkeypatch.delenv("AGENT_ALLOW_PRIVATE_URLS", raising=False)
    dns = {
        "example.com": "93.184.216.34",
        "localhost": "127.0.0.1",
        "metadata.internal": "169.254.169.254",
        "lan.example": "192.168.1.10",
        "v6loop.example": "::1",
        "mapped.example": "::ffff:127.0.0.1",
    }
    monkeypatch.setattr(tools.socket, "getaddrinfo", _fake_resolver(dns))
    contacted = []
    routes = {}

    def fake_request(method, url, **kwargs):
        contacted.append((method, url))
        return routes.get(url, lambda: _FakeResponse(url, body=b'{"ok": true}'))()

    monkeypatch.setattr(tools.requests, "request", fake_request)
    return contacted, routes


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:2024/threads",
        "http://127.0.0.1/",
        "http://metadata.internal/latest/meta-data/",
        "http://lan.example/admin",
        "http://v6loop.example/",
        "http://mapped.example/",
        "file:///etc/passwd",
        "gopher://example.com/",
    ],
)
def test_non_public_targets_are_blocked(network, url):
    contacted, _ = network
    result = tools.http_request.invoke({"url": url})
    assert result["success"] is False
    assert "Blocked request" in result["content"]
    assert contacted == []


def test_public_target_is_allowed(network):
    contacted, _ = network
    result = tools.http_request.invoke({"url": "https://example.com/api"})
    assert result["success"] is True
    assert result["content"] == {"ok": True}
    assert contacted == [("GET", "https://example.com/api")]


def test_redirect_to_private_address_is_blocked(network):
    contacted, routes = network
    routes["https://example.com/r"] = lambda: _FakeResponse(
        "https://example.com/r",
        status=302,
        headers={"Location": "http://169.254.169.254/latest/meta-data/"},
    )
    result = tools.fetch_url.invoke({"url": "https://example.com/r"})
    assert result["success"] is False
    assert contacted == [("GET", "https://example.com/r")]


def test_response_body_is_capped(network, monkeypatch):
    _, routes = network
    monkeypatch.setattr(tools, "_MAX_RESPONSE_BYTES", 10)
    routes["https://example.com/big"] = lambda: _FakeResponse(
        "https://example.com/big", body=b"x" * 100
    )
    result = tools.http_request.invoke({"url": "https://example.com/big"})
    assert result["truncated"] is True
    assert result["content"] == "x" * 10


def test_private_urls_can_be_explicitly_allowed(network, monkeypatch):
    contacted, _ = network
    monkeypatch.setenv("AGENT_ALLOW_PRIVATE_URLS", "1")
    result = tools.http_request.invoke({"url": "http://localhost:3000/"})
    assert result["success"] is True
    assert contacted == [("GET", "http://localhost:3000/")]
