from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_assets_and_native_engines():
 h=(ROOT/"hooks.py").read_text();j=(ROOT/"public/js/journey_experience.js").read_text();c=(ROOT/"public/css/journey_experience.css").read_text()
 assert "/assets/qorg/js/journey_experience.js" in h and "/assets/qorg/css/journey_experience.css" in h
 assert "generic_journeys.get_document_journeys" in j
 assert "form-refresh" in j and "frm.doctype !== \"Project\"" not in j
 assert "set_value" not in j and "add_custom_button" not in j
 assert "Document journey" in j and "QOrg" not in j
 assert "overflow-x:auto" in c and "@media(max-width:767px)" in c and "!important" not in c
