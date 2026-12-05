from pathlib import Path
import csv
import json


def _root():
    return Path(__file__).parents[2]


def _templates():
    base = Path(__file__).parents[1] / "templates"
    return [
        (base / "official_memorandum.html").read_text(encoding="utf-8"),
        (base / "official_memorandum_without_signatures.html").read_text(encoding="utf-8"),
    ]


def test_frappe_language_and_direction_contract():
    for html in _templates():
        assert '{% set rtl = is_rtl() %}' in html
        assert 'print_direction = "rtl" if rtl else "ltr"' in html
        assert 'class="official-memo {{ print_direction }}"' in html
        assert 'dir="{{ print_direction }}"' in html
        assert 'layout_direction' not in html
        assert 'frappe.lang or doc.language' not in html


def test_currency_translation_contract():
    for html in _templates():
        assert '{{ _(row.currency) }}' in html
        assert '{{ _(cur) }}:' in html
        assert 'currency_title' not in html
        assert 'fmt_money(row.amount' not in html
        assert 'fmt_money(total_amount' not in html


def test_arabic_layout_contract():
    for html in _templates():
        assert 'unicode-bidi:plaintext' in html
        assert 'text-align:center!important' in html
        assert 'text-decoration:underline!important' in html
        assert '.official-memo.rtl .data-table' in html
        assert '.official-memo.rtl .totals' in html


def test_signed_and_unsigned_share_identical_body():
    signed, unsigned = _templates()
    assert signed.splitlines()[2:] == unsigned.splitlines()[2:]


def test_language_field_and_legacy_migration_contract():
    meta = json.loads((_root() / "doctype" / "official_memorandum" / "official_memorandum.json").read_text())
    language = next(field for field in meta["fields"] if field["fieldname"] == "language")
    assert language["fieldtype"] == "Link"
    assert language["options"] == "Language"
    assert language["default"] == "ar"
    provisioning = (Path(__file__).parents[1] / "provisioning.py").read_text()
    assert '_reconcile_legacy_language_values()' in provisioning
    assert '"Arabic": "ar"' in provisioning
    assert '"English": "en"' in provisioning


def test_translation_catalog_has_unique_iso_codes():
    path = _root().parents[0] / "translations" / "ar.csv"
    rows = list(csv.reader(path.open(encoding="utf-8")))
    keys = [row[0] for row in rows if row]
    assert len(keys) == len(set(keys))
    mapping = {row[0]: row[1] for row in rows if len(row) > 1}
    assert mapping["USD"] == "دولار أمريكي"
    assert mapping["SAR"] == "ريال سعودي"
    assert mapping["YER"] == "ريال يمني"
    assert "$" not in mapping


def test_non_destructive_provisioning_contract():
    provisioning = (Path(__file__).parents[1] / "provisioning.py").read_text()
    assert 'config.set("signature_mappings", [])' not in provisioning
    assert 'frappe.get_single("Print Settings")' in provisioning
    assert '"standard":"No"' in provisioning


def test_deployed_legacy_template_hashes_are_managed():
    import json
    registry=json.loads((Path(__file__).parents[1]/"managed_template_hashes.json").read_text())
    assert "d3ad4dc06d9a18a8faeee502199191a07ac069d7bfbfdfaee0c2d0e8168a2e4e" in registry["Official Memorandum"]
    assert "1fc58f9ec8b8363c59bc8d25a1e89f4e4aa470248fd7e81c9b799ed74c52ea72" in registry["Official Memorandum - Without Signatures"]


def test_compact_heading_row_contract():
    root=Path(__file__).parents[1]
    for name in ("official_memorandum.html", "official_memorandum_without_signatures.html"):
        html=(root/"templates"/name).read_text()
        assert 'class="memo-heading-row"' in html
        assert 'grid-template-columns:minmax(0,1fr) minmax(42mm,1.3fr) minmax(0,1fr)' in html
        assert 'class="memo-reference-line"' not in html
        assert html.find('class="memo-reference"') < html.find('class="memo-title"') < html.find('class="memo-date"')
