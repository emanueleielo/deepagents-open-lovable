"""Custom tools for the frontend agent."""

import base64
import binascii
import ipaddress
import json
import os
import shutil
import socket
import subprocess
import tempfile
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit

import requests
import urllib3
from langchain.tools import ToolRuntime
from langchain_core.tools import StructuredTool, tool
from markdownify import markdownify
from tavily import TavilyClient

# Initialize Tavily client if API key is available
_tavily_api_key = os.environ.get("TAVILY_API_KEY")
tavily_client = TavilyClient(api_key=_tavily_api_key) if _tavily_api_key else None

# --- Outbound HTTP guard ----------------------------------------------------
# http_request and fetch_url are driven by the model, whose input includes
# untrusted web content. Without a guard, a prompt injection can make the
# server call loopback/LAN/cloud-metadata endpoints (SSRF), e.g. the
# unauthenticated LangGraph API on localhost:2024 or 169.254.169.254.
# Set AGENT_ALLOW_PRIVATE_URLS=1 to opt out (e.g. to test a local API).
_MAX_REDIRECTS = 5
_MAX_RESPONSE_BYTES = 5 * 1024 * 1024
_MAX_TIMEOUT_SECONDS = 60
_SENSITIVE_HEADERS = frozenset({"authorization", "cookie", "proxy-authorization"})


class UnsafeURLError(ValueError):
    """Raised when a URL targets a non-public address or unsupported scheme."""


def _allow_private_urls() -> bool:
    return os.environ.get("AGENT_ALLOW_PRIVATE_URLS", "").lower() in {"1", "true", "yes"}


def _is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


def _check_public_url(url: str) -> str | None:
    """Reject non-http(s) URLs and hosts that resolve to non-public addresses.

    Returns the vetted IP address the request must connect to, or None when
    private URLs are allowed (normal resolution then applies).
    """
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise UnsafeURLError(f"Only http and https URLs are allowed, got {parts.scheme!r}")
    host = parts.hostname
    if not host:
        raise UnsafeURLError("URL has no host")
    try:
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError as e:
        raise UnsafeURLError(f"Invalid port in URL: {e}") from e
    if _allow_private_urls():
        return None
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise UnsafeURLError(f"Could not resolve host {host!r}: {e}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%", 1)[0])
        if not _is_public_ip(ip):
            raise UnsafeURLError(
                f"Refusing to connect to non-public address {ip} for host {host!r}"
            )
    if not infos:
        raise UnsafeURLError(f"Could not resolve host {host!r}")
    return infos[0][4][0].split("%", 1)[0]


# --- Connecting to the vetted address ---------------------------------------
# Resolving the host again when connecting would let a DNS server answer the
# check with a public address and the connection with a private one (DNS
# rebinding). These urllib3 connections dial the IP that was checked while
# keeping the hostname for the Host header, TLS SNI and certificate checks.


def _connect_to(conn: urllib3.connection.HTTPConnection, ip: str):
    try:
        sock = urllib3.util.connection.create_connection(
            (ip, conn.port),
            conn.timeout,
            source_address=conn.source_address,
            socket_options=conn.socket_options,
        )
    except socket.timeout as e:
        raise urllib3.exceptions.ConnectTimeoutError(
            conn, f"Connection to {conn.host} timed out. (connect timeout={conn.timeout})"
        ) from e
    except OSError as e:
        raise urllib3.exceptions.NewConnectionError(
            conn, f"Failed to establish a new connection: {e}"
        ) from e
    return sock


class _PinnedIPAdapter(requests.adapters.HTTPAdapter):
    """HTTPAdapter whose connections all go to one pre-resolved IP."""

    def __init__(self, ip: str):
        self._ip = ip
        super().__init__(max_retries=0)

    def init_poolmanager(self, *args: Any, **kwargs: Any) -> None:
        super().init_poolmanager(*args, **kwargs)
        ip = self._ip

        class _HTTPConnection(urllib3.connection.HTTPConnection):
            def _new_conn(self):
                return _connect_to(self, ip)

        class _HTTPSConnection(urllib3.connection.HTTPSConnection):
            def _new_conn(self):
                return _connect_to(self, ip)

        class _HTTPPool(urllib3.HTTPConnectionPool):
            ConnectionCls = _HTTPConnection

        class _HTTPSPool(urllib3.HTTPSConnectionPool):
            ConnectionCls = _HTTPSConnection

        self.poolmanager.pool_classes_by_scheme = {"http": _HTTPPool, "https": _HTTPSPool}


def _send(
    method: str, url: str, pinned_ip: str | None, **kwargs: Any
) -> requests.Response:
    """Send one request (no redirects), connecting to *pinned_ip* when given."""
    if pinned_ip is None:
        return requests.request(method, url, **kwargs)
    session = requests.Session()
    # No proxies from the environment: a proxy would do its own resolution.
    session.trust_env = False
    adapter = _PinnedIPAdapter(pinned_ip)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    try:
        response = session.request(method, url, **kwargs)
    except BaseException:
        session.close()
        raise
    # Closing the response also releases the session's pool.
    original_close = response.close

    def close() -> None:
        original_close()
        session.close()

    response.close = close  # type: ignore[method-assign]
    return response


def _guarded_request(
    method: str, url: str, *, timeout: float, **kwargs: Any
) -> tuple[requests.Response, bytes, bool]:
    """requests.request with SSRF checks on every hop and a response size cap.

    Returns (response, body, truncated). Redirects are followed manually so
    each Location is validated before it is contacted.
    """
    timeout = max(1.0, min(float(timeout), _MAX_TIMEOUT_SECONDS))
    headers = dict(kwargs.pop("headers", None) or {})
    for _ in range(_MAX_REDIRECTS + 1):
        pinned_ip = _check_public_url(url)
        response = _send(
            method,
            url,
            pinned_ip,
            headers=headers,
            timeout=timeout,
            allow_redirects=False,
            stream=True,
            **kwargs,
        )
        location = response.headers.get("location")
        if response.is_redirect and location:
            response.close()
            next_url = urljoin(url, location)
            if urlsplit(next_url).hostname != urlsplit(url).hostname:
                headers = {k: v for k, v in headers.items() if k.lower() not in _SENSITIVE_HEADERS}
            if response.status_code == 303 or (
                response.status_code in (301, 302) and method.upper() == "POST"
            ):
                method = "GET"
                kwargs.pop("data", None)
                kwargs.pop("json", None)
            kwargs.pop("params", None)  # already encoded into Location
            url = next_url
            continue

        body = bytearray()
        truncated = False
        try:
            for chunk in response.iter_content(chunk_size=65536):
                body.extend(chunk)
                if len(body) > _MAX_RESPONSE_BYTES:
                    del body[_MAX_RESPONSE_BYTES:]
                    truncated = True
                    break
        finally:
            response.close()
        return response, bytes(body), truncated
    raise requests.exceptions.TooManyRedirects(f"Exceeded {_MAX_REDIRECTS} redirects")


def _decode_body(response: requests.Response, body: bytes) -> str:
    encoding = response.encoding or response.apparent_encoding or "utf-8"
    try:
        return body.decode(encoding, errors="replace")
    except LookupError:
        return body.decode("utf-8", errors="replace")


@tool
def http_request(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    data: str | dict | None = None,
    params: dict[str, str] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    """Make HTTP requests to APIs and web services.

    Args:
        url: Target URL
        method: HTTP method (GET, POST, PUT, DELETE, etc.)
        headers: HTTP headers to include
        data: Request body data (string or dict)
        params: URL query parameters
        timeout: Request timeout in seconds

    Returns:
        Dictionary with response data including status, headers, and content
    """
    try:
        kwargs: dict[str, Any] = {}

        if headers:
            kwargs["headers"] = headers
        if params:
            kwargs["params"] = params
        if data:
            if isinstance(data, dict):
                kwargs["json"] = data
            else:
                kwargs["data"] = data

        response, body, truncated = _guarded_request(
            method.upper(), url, timeout=timeout, **kwargs
        )

        text = _decode_body(response, body)
        try:
            content = json.loads(text) if not truncated else text
        except ValueError:
            content = text

        result = {
            "success": response.status_code < 400,
            "status_code": response.status_code,
            "headers": dict(response.headers),
            "content": content,
            "url": response.url,
        }
        if truncated:
            result["truncated"] = True
        return result

    except UnsafeURLError as e:
        return {
            "success": False,
            "status_code": 0,
            "headers": {},
            "content": f"Blocked request: {e!s}",
            "url": url,
        }

    except requests.exceptions.Timeout:
        return {
            "success": False,
            "status_code": 0,
            "headers": {},
            "content": f"Request timed out after {timeout} seconds",
            "url": url,
        }
    except requests.exceptions.RequestException as e:
        return {
            "success": False,
            "status_code": 0,
            "headers": {},
            "content": f"Request error: {e!s}",
            "url": url,
        }
    except Exception as e:
        return {
            "success": False,
            "status_code": 0,
            "headers": {},
            "content": f"Error making request: {e!s}",
            "url": url,
        }


@tool
def web_search(
    query: str,
    max_results: int = 5,
    topic: Literal["general", "news", "finance"] = "general",
    include_raw_content: bool = False,
) -> dict[str, Any]:
    """Search the web using Tavily for current information and documentation.

    This tool searches the web and returns relevant results. After receiving results,
    you MUST synthesize the information into a natural, helpful response for the user.

    Args:
        query: The search query (be specific and detailed)
        max_results: Number of results to return (default: 5)
        topic: Search topic type - "general" for most queries, "news" for current events
        include_raw_content: Include full page content (warning: uses more tokens)

    Returns:
        Dictionary containing:
        - results: List of search results, each with:
            - title: Page title
            - url: Page URL
            - content: Relevant excerpt from the page
            - score: Relevance score (0-1)
        - query: The original search query

    IMPORTANT: After using this tool:
    1. Read through the 'content' field of each result
    2. Extract relevant information that answers the user's question
    3. Synthesize this into a clear, natural language response
    4. Cite sources by mentioning the page titles or URLs
    5. NEVER show the raw JSON to the user - always provide a formatted response
    """
    if tavily_client is None:
        return {
            "error": "Tavily API key not configured. Please set TAVILY_API_KEY environment variable.",
            "query": query,
        }

    try:
        return tavily_client.search(
            query,
            max_results=max_results,
            include_raw_content=include_raw_content,
            topic=topic,
        )
    except Exception as e:
        return {"error": f"Web search error: {e!s}", "query": query}


@tool
def fetch_url(url: str, timeout: int = 30) -> dict[str, Any]:
    """Fetch content from a URL and convert HTML to markdown format.

    This tool fetches web page content and converts it to clean markdown text,
    making it easy to read and process HTML content. After receiving the markdown,
    you MUST synthesize the information into a natural, helpful response for the user.

    Args:
        url: The URL to fetch (must be a valid HTTP/HTTPS URL)
        timeout: Request timeout in seconds (default: 30)

    Returns:
        Dictionary containing:
        - success: Whether the request succeeded
        - url: The final URL after redirects
        - markdown_content: The page content converted to markdown
        - status_code: HTTP status code
        - content_length: Length of the markdown content in characters

    IMPORTANT: After using this tool:
    1. Read through the markdown content
    2. Extract relevant information that answers the user's question
    3. Synthesize this into a clear, natural language response
    4. NEVER show the raw markdown to the user unless specifically requested
    """
    try:
        response, body, _ = _guarded_request(
            "GET",
            url,
            timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0 (compatible; DeepAgents/1.0)"},
        )
        response.raise_for_status()

        # Convert HTML content to markdown
        markdown_content = markdownify(_decode_body(response, body))

        return {
            "success": True,
            "url": str(response.url),
            "markdown_content": markdown_content,
            "status_code": response.status_code,
            "content_length": len(markdown_content),
        }
    except Exception as e:
        return {"success": False, "error": f"Fetch URL error: {e!s}", "url": url}


BUILD_APP_DESCRIPTION = """Build and verify the Next.js application to check for compilation errors.

This tool automatically reads all files from the current state, writes them to a
temporary directory, runs npm install and npm run build, and returns the build
output including any errors.

You do NOT need to read files before calling this tool - it has direct access
to all files in the state.

Returns:
    Dictionary containing:
    - success: Whether the build succeeded (boolean)
    - install_output: Output from npm install
    - build_output: Output from npm run build
    - errors: List of error messages if build failed
    - warnings: List of warning messages

IMPORTANT: Always call this tool after finishing your code to verify:
1. All dependencies can be installed
2. TypeScript compiles without errors
3. Next.js build succeeds
4. No missing imports or type errors

If the build fails, read the errors carefully and fix them before telling
the user the code is ready."""


def _file_data_to_bytes(file_data: Any) -> bytes | None:
    """Convert a deepagents state file entry to raw bytes.

    Supports the current FileData format ({"content": str, "encoding":
    "utf-8" | "base64"}), the legacy list-of-lines format
    ({"content": ["line1", ...]}) and bare strings. Returns None for
    entries that cannot be interpreted.
    """
    if isinstance(file_data, str):
        return file_data.encode("utf-8")
    if not isinstance(file_data, dict) or "content" not in file_data:
        return None

    content = file_data.get("content")
    if isinstance(content, list):
        return "\n".join(str(line) for line in content).encode("utf-8")
    if not isinstance(content, str):
        return None
    if file_data.get("encoding") == "base64":
        try:
            return base64.b64decode(content, validate=True)
        except (binascii.Error, ValueError):
            return None
    return content.encode("utf-8")


# Environment variables passed to npm. Everything else (notably
# ANTHROPIC_API_KEY, TAVILY_API_KEY, LANGSMITH_API_KEY) is withheld, because
# the build runs code the model wrote (next.config.js, the build script).
_SUBPROCESS_ENV_ALLOWLIST = frozenset(
    {
        "PATH",
        "HOME",
        "USER",
        "LOGNAME",
        "SHELL",
        "LANG",
        "LC_ALL",
        "TMPDIR",
        "TEMP",
        "TMP",
        "SYSTEMROOT",
        "APPDATA",
        "LOCALAPPDATA",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "http_proxy",
        "https_proxy",
        "no_proxy",
        "NVM_DIR",
        "NVM_BIN",
    }
)


def _subprocess_env(**extra: str) -> dict[str, str]:
    """Minimal environment for npm: no API keys or other server secrets."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k in _SUBPROCESS_ENV_ALLOWLIST or k.upper().startswith("NPM_CONFIG_")
    }
    env.update(extra)
    return env


def _resolve_build_path(base_dir: str, file_path: str) -> str | None:
    """Map a virtual state path (e.g. "/app/src/page.tsx") into base_dir.

    Returns None when the path is empty, contains NUL bytes, or would resolve
    outside base_dir (via "..", an absolute path such as "//etc/x", or a
    Windows drive). State can be written directly through the LangGraph API,
    so these paths must be treated as untrusted.
    """
    rel = file_path
    if rel.startswith("/app/"):
        rel = rel[len("/app/"):]
    rel = rel.lstrip("/\\")
    if not rel or "\x00" in rel:
        return None

    base = os.path.realpath(base_dir)
    target = os.path.realpath(os.path.join(base, rel))
    if target == base or os.path.commonpath([base, target]) != base:
        return None
    return target


def _build_app_impl(runtime: ToolRuntime) -> dict[str, Any]:
    """Internal implementation of build_app that accesses files from state."""
    # Get files directly from state - no need for agent to pass them
    state_files = runtime.state.get("files", {})

    if not state_files:
        return {
            "success": False,
            "install_output": "",
            "build_output": "",
            "errors": ["No files found in state. Create some files first."],
            "warnings": [],
        }

    temp_dir = None
    try:
        # Create temporary directory
        temp_dir = tempfile.mkdtemp(prefix="nextjs-build-")

        # Write files to temp directory
        skipped_paths: list[str] = []
        for file_path, file_data in state_files.items():
            # Skip non-app files (like /memory/)
            if file_path.startswith("/memory/"):
                continue

            content = _file_data_to_bytes(file_data)
            if content is None:
                continue

            # Map the virtual path into temp_dir; never write outside it.
            full_path = _resolve_build_path(temp_dir, file_path)
            if full_path is None:
                skipped_paths.append(file_path)
                continue

            # Create parent directories
            parent_dir = os.path.dirname(full_path)
            if parent_dir:
                os.makedirs(parent_dir, exist_ok=True)

            # Write file
            with open(full_path, "wb") as f:
                f.write(content)

        # Check if package.json exists
        package_json_path = os.path.join(temp_dir, "package.json")
        if not os.path.exists(package_json_path):
            return {
                "success": False,
                "install_output": "",
                "build_output": "",
                "errors": ["package.json not found. Cannot build without it."],
                "warnings": [],
            }

        # Run npm install
        # --ignore-scripts: lifecycle scripts (preinstall/postinstall) of the
        # generated package.json or any dependency must not run on the host.
        install_result = subprocess.run(
            ["npm", "install", "--legacy-peer-deps", "--ignore-scripts"],
            cwd=temp_dir,
            env=_subprocess_env(),
            capture_output=True,
            text=True,
            timeout=120,  # 2 minute timeout for install
        )

        install_output = install_result.stdout + install_result.stderr

        if install_result.returncode != 0:
            return {
                "success": False,
                "install_output": install_output,
                "build_output": "",
                "errors": [f"npm install failed:\n{install_output}"],
                "warnings": [],
            }

        # Run npm run build
        build_result = subprocess.run(
            ["npm", "run", "build"],
            cwd=temp_dir,
            capture_output=True,
            text=True,
            timeout=180,  # 3 minute timeout for build
            env=_subprocess_env(CI="true", NEXT_TELEMETRY_DISABLED="1"),
        )

        build_output = build_result.stdout + build_result.stderr

        # Extract errors and warnings
        errors = []
        warnings = []

        for line in build_output.split("\n"):
            line_lower = line.lower()
            if "error" in line_lower and ("ts(" in line or "typescript" in line_lower or "module not found" in line_lower or "cannot find" in line_lower):
                errors.append(line.strip())
            elif "warn" in line_lower:
                warnings.append(line.strip())

        success = build_result.returncode == 0
        skipped_warnings = [
            f"Skipped file with unsafe path: {p!r}" for p in skipped_paths
        ]

        return {
            "success": success,
            "install_output": install_output[-2000:] if len(install_output) > 2000 else install_output,
            "build_output": build_output[-5000:] if len(build_output) > 5000 else build_output,
            "errors": errors if not success else [],
            "warnings": skipped_warnings + warnings[:10],
        }

    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "install_output": "",
            "build_output": "",
            "errors": ["Build timed out. The build process took too long."],
            "warnings": [],
        }
    except FileNotFoundError:
        return {
            "success": False,
            "install_output": "",
            "build_output": "",
            "errors": ["npm not found. Make sure Node.js and npm are installed."],
            "warnings": [],
        }
    except Exception as e:
        return {
            "success": False,
            "install_output": "",
            "build_output": "",
            "errors": [f"Build error: {e!s}"],
            "warnings": [],
        }
    finally:
        # Clean up temp directory
        if temp_dir and os.path.exists(temp_dir):
            try:
                shutil.rmtree(temp_dir)
            except Exception:
                pass  # Ignore cleanup errors


# Create the build_app tool using StructuredTool to get runtime access
build_app = StructuredTool.from_function(
    name="build_app",
    description=BUILD_APP_DESCRIPTION,
    func=_build_app_impl,
)
