from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]


def test_dashboard_limits_history_to_seven_days_and_fourteen_rows():
    api = (ROOT / "qorg/qorg/attendance/api.py").read_text()
    services = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    assert "recent_attendance_logs(employee.name, days=7, limit=14)" in api
    assert '"history_days": 7' in api
    assert '"history_limit": 14' in api
    assert "def recent_attendance_logs(employee, days=7, limit=14):" in services
    assert "add_days(today(), -(days - 1))" in services
    assert 'filters["time"] = [">=",' in services


def test_mobile_attendance_surfaces_use_web_theme_tokens():
    css = (ROOT / "qorg/public/css/mobile_attendance.css").read_text()
    for token in (
        "--qorg-web-surface-bg", "--qorg-web-control-bg",
        "--qorg-web-field-border", "--qorg-web-field-text",
        "--qorg-web-muted-text", "--qorg-web-field-radius",
    ):
        assert token in css
    assert ".qa-facts div" in css
    assert ".qa-log-item" in css
    assert ".qa-location-summary" in css


def test_attendance_copy_discloses_seven_day_window():
    html = (ROOT / "qorg/www/mobile-attendance/index.html").read_text()
    assert "Verified attendance activity from the last 7 days" in html


def test_standard_list_geometry_spans_scrollable_content_without_color_override():
    vue = (ROOT / "islands/src/shared/StandardList.vue").read_text()
    css = (ROOT / "islands/src/shared/theme.css").read_text()
    assert "qorg-standard-list-scroll" in vue
    assert "qorg-standard-list-content" not in vue
    assert '<List class="qorg-standard-list' in vue
    assert '.qorg-standard-list[data-slot="list"]' in css
    assert "inline-size: max-content" in css
    assert 'data-slot="list-header"' in css
    assert 'data-slot="list-row"' in css
    geometry = css[css.index("StandardList geometry only"):]
    assert "background:" not in geometry
    assert "color:" not in geometry
