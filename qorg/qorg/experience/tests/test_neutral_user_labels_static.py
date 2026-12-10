from pathlib import Path
import json
import re

ROOT = Path(__file__).resolve().parents[3]


def test_new_experience_surfaces_use_neutral_user_labels():
    files = [
        ROOT / "public/js/qorg_smart_desktop_v223.js",
    ]
    forbidden = re.compile(r'''__\(["'](?:QOrg|Q Org)[^"']*["']\)|"title"\s*:\s*"(?:QOrg|Q Org)''')
    for path in files:
        assert not forbidden.search(path.read_text(encoding="utf-8")), path


def test_technical_module_identity_is_preserved():
    hooks=(ROOT / "hooks.py").read_text(encoding="utf-8")
    assert "app_name = 'qorg'" in hooks
    assert "app_title = 'QOrg'" in hooks
