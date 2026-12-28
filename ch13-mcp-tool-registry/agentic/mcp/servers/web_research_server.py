"""Web research MCP server (server name: web-research-mcp).

`web.fetch` is deliberately restricted: only hosts in the manifest allowlist are reachable,
only https (or http to localhost in tests), and private/loopback/link-local IP literals are
refused. This is the SSRF and egress control required by PRD-005 and the security baseline.
The demo never opens a socket: allowlisted pages come from fixtures in samples/web/.

Run standalone over stdio:  python -m agentic.mcp.servers.web_research_server
"""

from __future__ import annotations

import ipaddress
from pathlib import Path
from urllib.parse import urlparse

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("web-research-mcp")

ALLOWED_HOSTS = frozenset({"docs.intranet.example"})
_FIXTURES = Path(__file__).resolve().parent.parent / "samples" / "web"


class EgressDenied(ValueError):
    pass


def check_url(url: str, allowed_hosts: frozenset[str] = ALLOWED_HOSTS) -> str:
    """Return the host if the URL is allowed, else raise EgressDenied."""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https":
        raise EgressDenied("only https URLs are allowed")
    if not host or host not in allowed_hosts:
        raise EgressDenied("host is not on the egress allowlist")
    if _is_ip_literal(host):
        raise EgressDenied("IP literals are not allowed")
    return host


def _is_ip_literal(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False  # a hostname, not an IP literal
    return True


@mcp.tool(name="web.fetch")
def web_fetch(url: str) -> dict[str, object]:
    """Fetch an allowlisted intranet page (demo: returns a fixture)."""
    host = check_url(url)
    name = urlparse(url).path.strip("/").replace("/", "_") or "index"
    fixture = _FIXTURES / f"{host}_{name}.txt"
    if not fixture.exists():
        return {"url": url, "status": 404, "content": ""}
    return {"url": url, "status": 200, "content": fixture.read_text()[:60000]}


if __name__ == "__main__":
    mcp.run()
