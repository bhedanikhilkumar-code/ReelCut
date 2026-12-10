"""The web UI's bundled assets are served offline from /static."""
from fastapi.testclient import TestClient

from app.main import app


def test_static_assets_are_served():
    client = TestClient(app)
    for path, kind in [
        ("/static/logo.svg", "image/svg+xml"),
        ("/static/sample.jpg", "image/jpeg"),
        ("/static/fonts/InterVariable.woff2", "font/woff2"),
    ]:
        res = client.get(path)
        assert res.status_code == 200, path
        assert res.headers["content-type"].startswith(kind), path
