"""The web page is served and stays in step with the domain."""

import re

from traffic_service.modules.traffic_lights.adapters.web.routes import STATIC_DIR
from traffic_service.modules.traffic_lights.domain.models import NEXT_STATE


def test_page_and_its_files_are_served(client) -> None:
    page = client.get("/")

    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    files = re.findall(r'(?:src|href)="(/static/[^"]+)"', page.text)
    assert len(files) == 2
    for file in files:
        assert client.get(file).status_code == 200


def test_missing_static_file_uses_the_common_error_shape(client) -> None:
    response = client.get("/static/nope.js")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_page_offers_the_same_order_as_the_domain() -> None:
    script = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    block = re.search(r"const NEXT_STATE = \{(.*?)\};", script, re.DOTALL).group(1)

    assert dict(re.findall(r'(\w+): "(\w+)"', block)) == {
        current.value: target.value for current, target in NEXT_STATE.items()
    }
