"""Deploy-ийн дараа хөтөч хуучин дизайн харуулахгүй: статик файл бүр no-cache, өөрчлөгдөөгүй бол 304."""
import pytest
from fastapi.testclient import TestClient

import server

client = TestClient(server.app)


@pytest.mark.parametrize("path", ["/", "/results.html", "/style.css?v=3", "/app.js?v=3"])
def test_static_revalidated(path):
    r = client.get(path)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    again = client.get(path, headers={"If-None-Match": r.headers["etag"]})
    assert again.status_code == 304 and again.headers["cache-control"] == "no-cache"
