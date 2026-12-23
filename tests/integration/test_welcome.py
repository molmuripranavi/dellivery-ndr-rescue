import re


def test_home_page_works_without_a_database_and_its_links_exist(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "Dellivery NDR Rescue" in page.text
    assert "/api/eval/conversations" in page.text
    assert "sleeps after 15 minutes" in page.text
    known = client.app.openapi()["paths"].keys() | {"/ops", "/docs"}
    links = re.findall(r'<a [^>]*href="([^"]+)"', page.text)
    assert len(links) == 3
    assert set(links) <= known


def test_monitoring_sites_can_send_head_requests(client):
    assert client.head("/").status_code == 200
    assert client.head("/health/live").status_code == 200
