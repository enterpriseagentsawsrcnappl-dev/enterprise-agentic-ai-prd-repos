"""Unit tests for the web research MCP server: egress allowlist and fixture-backed fetch."""

from __future__ import annotations

import pytest

from agentic.mcp.servers import web_research_server as wr
from agentic.mcp.servers.web_research_server import EgressDenied, check_url, web_fetch

HOST = "docs.intranet.example"


def test_allowlisted_https_host_is_returned_lowercased():
    assert check_url("https://DOCS.intranet.example/policies/travel") == HOST


@pytest.mark.parametrize("url", [
    "http://docs.intranet.example/x",       # plain http is refused
    "ftp://docs.intranet.example/x",        # other schemes too
    "https://evil.example/x",               # not on the allowlist
    "https:///policies",                    # no host at all
    "https://docs.intranet.example.evil.example/x",  # look-alike host
])
def test_refused_urls_raise_egress_denied(url):
    with pytest.raises(EgressDenied):
        check_url(url)


@pytest.mark.parametrize("url", [
    "https://127.0.0.1/x",
    "https://169.254.169.254/latest/meta-data",
    "https://[::1]/x",
])
def test_ip_literals_are_refused_even_when_they_are_on_the_allowlist(url):
    with pytest.raises(EgressDenied):
        check_url(url, allowed_hosts=frozenset({"127.0.0.1", "169.254.169.254", "::1"}))


def test_ip_literal_refusal_is_explicit_when_allowlisted():
    with pytest.raises(EgressDenied, match="IP literals"):
        check_url("https://10.0.0.5/x", allowed_hosts=frozenset({"10.0.0.5"}))


def test_custom_allowlist_is_honoured():
    assert check_url("https://wiki.example/a", allowed_hosts=frozenset({"wiki.example"})) == "wiki.example"


def test_web_fetch_returns_fixture_content_for_an_allowlisted_page(tmp_path, monkeypatch):
    monkeypatch.setattr(wr, "_FIXTURES", tmp_path)
    (tmp_path / f"{HOST}_policies_travel.txt").write_text("Book flights through the portal.")

    out = web_fetch(f"https://{HOST}/policies/travel")

    assert out == {"url": f"https://{HOST}/policies/travel", "status": 200,
                   "content": "Book flights through the portal."}


def test_web_fetch_root_path_maps_to_index_fixture(tmp_path, monkeypatch):
    monkeypatch.setattr(wr, "_FIXTURES", tmp_path)
    (tmp_path / f"{HOST}_index.txt").write_text("home")
    assert web_fetch(f"https://{HOST}/")["content"] == "home"


def test_web_fetch_missing_page_is_a_404_with_no_content(tmp_path, monkeypatch):
    monkeypatch.setattr(wr, "_FIXTURES", tmp_path)
    out = web_fetch(f"https://{HOST}/not/there")
    assert out == {"url": f"https://{HOST}/not/there", "status": 404, "content": ""}


def test_web_fetch_truncates_large_pages_to_60000_characters(tmp_path, monkeypatch):
    monkeypatch.setattr(wr, "_FIXTURES", tmp_path)
    (tmp_path / f"{HOST}_big.txt").write_text("a" * 70000)
    assert len(web_fetch(f"https://{HOST}/big")["content"]) == 60000


def test_web_fetch_never_opens_a_disallowed_url(tmp_path, monkeypatch):
    monkeypatch.setattr(wr, "_FIXTURES", tmp_path)
    with pytest.raises(EgressDenied):
        web_fetch("https://169.254.169.254/latest/meta-data")
