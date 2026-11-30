from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]


def test_attendance_history_retains_compact_scroll_and_theme_tokens():
    css = (ROOT / "qorg/public/css/mobile_attendance.css").read_text()
    tail = css[css.rindex("Compact attendance history"):]
    assert "overflow-y: auto" in tail
    assert "scrollbar-gutter: stable" in tail
    assert "max-height: calc((3.45rem * 3)" in tail
    assert "max-height: calc((3.45rem * 6)" in tail
    for token in (
        "--qorg-web-control-bg", "--qorg-web-field-border",
        "--qorg-web-field-text", "--qorg-web-muted-text",
    ):
        assert token in tail


def test_standard_list_root_owns_intrinsic_scroll_width():
    vue = (ROOT / "islands/src/shared/StandardList.vue").read_text()
    css = (ROOT / "islands/src/shared/theme.css").read_text()
    assert "qorg-standard-list-content" not in vue
    assert '<List class="qorg-standard-list' in vue
    assert '.qorg-standard-list[data-slot="list"]' in css
    assert "inline-size: max-content" in css
    assert 'data-slot="list-header"' in css
    assert 'data-slot="list-row"' in css
    geometry = css[css.index("StandardList geometry only") :]
    assert "background:" not in geometry
    assert "color:" not in geometry
