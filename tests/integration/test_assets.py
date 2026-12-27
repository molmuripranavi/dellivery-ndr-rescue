import re

import pytest

from app.web.assets import FOLDER, static


@pytest.mark.parametrize("path", ["/", "/demo", "/ops", "/ops/login"])
def test_every_page_links_a_stylesheet_that_returns_css(client, path):
    page = client.get(path)  # /ops redirects to the sign-in page
    assert page.status_code == 200
    sheets = re.findall(r'<link rel="stylesheet" href="([^"]+)"', page.text)
    assert sheets == [static("style.css")]
    css = client.get(sheets[0])
    assert css.status_code == 200
    assert css.headers["content-type"].startswith("text/css")
    assert css.text == (FOLDER / "style.css").read_text()
    assert ".icon {" in css.text and "<html" not in css.text


def test_only_the_current_version_is_kept_without_asking_again(client):
    """Otherwise a browser can show a new page with the styles of an older deploy."""
    current = client.get(static("style.css"))
    assert "immutable" in current.headers["cache-control"]
    for address in ("/static/style.css", "/static/style.css?v=older"):
        assert client.get(address).headers["cache-control"] == "no-cache", address
    assert client.get("/").headers["cache-control"] == "no-cache"
    assert client.get("/ops/login").headers["cache-control"] == "no-store"


def test_pages_name_files_with_their_version_and_icons_have_a_size(client):
    for path in ("/", "/demo", "/ops/login"):
        page = client.get(path).text
        files = set(re.findall(r'(?:src|href)="(/static/[^"#]+)', page)) - {"/static/inter.woff2"}
        assert files and all("?v=" in file for file in files), files
        assert all(
            ' width="' in tag and ' height="' in tag for tag in re.findall(r"<svg[^>]*>", page)
        )
