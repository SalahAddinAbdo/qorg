import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def test_page_registration():
    page = json.loads((ROOT / "qorg/page/my_work_center/my_work_center.json").read_text())
    assert page["name"] == "my-work-center"
    js = (ROOT / "qorg/page/my_work_center/my_work_center.js").read_text()
    assert "get_my_work" in js and "escape_html" in js

def test_workspace_card_and_sidebar():
    w = json.loads((ROOT / "people_and_workforce/workspace/people_and_workforce/people_and_workforce.json").read_text())
    assert any(x.get("link_to") == "my-work-center" for x in w["links"])
    assert any(x.get("data",{}).get("card_name") == "Personal Work Center" for x in json.loads(w["content"]))
    s = json.loads((ROOT / "people_and_workforce/sidebar/people_and_workforce/people_and_workforce.json").read_text())
    assert any(x.get("link_to") == "my-work-center" for x in s["items"])
