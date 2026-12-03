import ast
from pathlib import Path

INDEXES = Path(__file__).parents[1] / "indexes.py"


def test_index_provisioning_never_executes_ddl_inside_patch():
    text = INDEXES.read_text(encoding="utf-8")
    lowered = text.lower()
    for forbidden in ("sql_ddl", "add_index("):
        assert forbidden not in lowered, forbidden
    assert "deferred-no-ddl-in-patch" in text
    assert "def snapshot" in text
    ast.parse(text)
