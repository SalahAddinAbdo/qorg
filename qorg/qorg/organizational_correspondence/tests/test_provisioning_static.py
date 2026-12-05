from pathlib import Path
def test_contract():
 s=(Path(__file__).parents[1]/"provisioning.py").read_text();assert 'get_single("Print Settings")' in s;assert 'page_number_mode":"Show"' in s;assert 'config.set("signature_mappings", [])' not in s;assert 'qorg-browser-print-context' in (Path(__file__).parents[1]/"templates"/"official_memorandum.html").read_text()
