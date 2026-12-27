import re

import pytest

from app.web import WEB_FOLDER


def links_on(page) -> set[str]:
    return set(re.findall(r'<a [^>]*href="([^"]+)"', page.text))


@pytest.mark.parametrize("path", ["/", "/demo", "/ops/login"])
def test_public_pages_need_no_database_and_every_link_works(client, path):
    page = client.get(path)
    assert page.status_code == 200
    menu = {"/", "/#how", "/#features", "/demo", "/ops"}
    assert menu | {"/docs", "/health/ready"} <= links_on(page)
    home = client.get("/").text
    known = client.app.openapi()["paths"].keys() | {"/", "/demo", "/ops", "/docs"}
    for link in links_on(page):
        address, _, section = link.partition("#")
        assert not section or f'id="{section}"' in (page.text if not address else home)
        assert not address or address in known


@pytest.mark.parametrize("path", ["/", "/demo", "/ops/login"])
def test_public_pages_only_use_files_we_serve(client, path):
    """The security policy blocks everything else: other sites, inline scripts and styles."""
    page = client.get(path)
    for file in set(re.findall(r'(?:src|href)="(/static/[^"#]+)', page.text)):
        assert client.get(file).status_code == 200, file
    icons = client.get("/static/icons.svg").text
    for name in re.findall(r"icons\.svg[^\"#]*#([\w-]+)", page.text):
        assert f'id="{name}"' in icons, name
    assert not re.search(r"<style|<script>| style=| onclick=", page.text)
    assert "http://" not in page.text.replace("http://testserver", "")


def test_chat_forms_wait_until_the_page_is_ready():
    """Sent too early, a form would reload the page and put the customer's words in the address."""
    for name in ("demo.html", "chat.html"):
        page = (WEB_FOLDER / "templates" / name).read_text()
        form = re.search(r"<form [^>]*hx-post.*?</form>", page, re.S).group()
        assert re.search(r"<button [^>]*data-ready disabled", form), name
    assert "static('ready.js')" in (WEB_FOLDER / "templates" / "base.html").read_text()


def test_home_page_content(client):
    page = client.get("/").text
    assert "Turn Failed Deliveries Into Successful Deliveries." in page
    assert "/api/eval/conversations" in page
    assert "sleeps after 15 minutes" in page
    assert "Example conversation" in page, "made-up content is labelled"


def test_monitoring_sites_can_send_head_requests(client):
    assert client.head("/").status_code == 200
    assert client.head("/health/live").status_code == 200
