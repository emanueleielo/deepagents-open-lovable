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


class _Network(tuple):
    """(contacted, routes), plus .pinned: the IP each request was sent to."""


@pytest.fixture
def network(monkeypatch):
    """Fake DNS + HTTP; records every URL actually contacted."""
    monkeypatch.delenv("AGENT_ALLOW_PRIVATE_URLS", raising=False)
    dns = {
        "example.com": "93.184.216.34",
        "other.example": "93.184.216.35",
        "localhost": "127.0.0.1",
        "metadata.internal": "169.254.169.254",
        "lan.example": "192.168.1.10",
        "v6loop.example": "::1",
        "mapped.example": "::ffff:127.0.0.1",
    }
    monkeypatch.setattr(tools.socket, "getaddrinfo", _fake_resolver(dns))
    contacted = []
    routes = {}

    def fake_send(method, url, pinned_ip, **kwargs):
        contacted.append((method, url))
        pinned.append(pinned_ip)
        return routes.get(url, lambda: _FakeResponse(url, body=b'{"ok": true}'))()

    pinned = []
    monkeypatch.setattr(tools, "_send", fake_send)
    net = _Network((contacted, routes))
    net.pinned = pinned
    return net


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


def test_connects_to_the_address_that_was_checked(network, monkeypatch):
    """DNS rebinding: a second lookup returning a private IP is never made."""
    contacted, _ = network
    answers = iter(["93.184.216.34", "127.0.0.1"])
    lookups = []

    def rebinding_resolver(host, port, *args, **kwargs):
        lookups.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (next(answers), port))]

    monkeypatch.setattr(tools.socket, "getaddrinfo", rebinding_resolver)
    result = tools.http_request.invoke({"url": "https://rebind.example/"})
    assert result["success"] is True
    assert lookups == ["rebind.example"]
    assert network.pinned == ["93.184.216.34"]


def test_each_redirect_hop_is_pinned(network):
    _, routes = network
    routes["https://example.com/r"] = lambda: _FakeResponse(
        "https://example.com/r", status=302, headers={"Location": "https://other.example/x"}
    )
    result = tools.fetch_url.invoke({"url": "https://example.com/r"})
    assert result["success"] is True
    assert network.pinned == ["93.184.216.34", "93.184.216.35"]


def test_private_urls_allowed_are_not_pinned(network, monkeypatch):
    monkeypatch.setenv("AGENT_ALLOW_PRIVATE_URLS", "1")
    tools.http_request.invoke({"url": "http://localhost:3000/"})
    assert network.pinned == [None]


def test_pinned_send_dials_the_ip_and_keeps_the_hostname():
    """Real socket: the .invalid host can't resolve, so success proves the
    connection went to the pinned IP, with the original Host header."""
    import http.server
    import threading

    seen = {}

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen["host"] = self.headers["Host"]
            body = b"pinned"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.handle_request, daemon=True)
    thread.start()
    try:
        response = tools._send(
            "GET", f"http://pinned.invalid:{port}/x", "127.0.0.1",
            timeout=5, allow_redirects=False, stream=True,
        )
        try:
            assert response.status_code == 200
            assert response.content == b"pinned"
        finally:
            response.close()
    finally:
        thread.join(timeout=5)
        server.server_close()
    assert seen["host"] == f"pinned.invalid:{port}"


def test_pinned_https_verifies_the_hostname_not_the_ip():
    adapter = tools._PinnedIPAdapter("93.184.216.34")
    pool = adapter.poolmanager.connection_from_url("https://example.com/")
    conn = pool._new_conn()
    assert conn.host == "example.com"  # used for SNI and certificate checks
    assert pool.ConnectionCls.__name__ == "_HTTPSConnection"
