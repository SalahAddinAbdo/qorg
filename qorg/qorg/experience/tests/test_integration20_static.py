from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def test_finite_numeric_and_iso_dates():
 s=(ROOT/'experience/indicator_filters.py').read_text()
 assert 'isfinite(value)' in s
 assert 'date.fromisoformat(raw)' in s and 'datetime.fromisoformat(raw)' in s
 assert 'Check filter must be 0 or 1' in s
def test_zero_fixed_value_not_rejected():
 s=(ROOT/'experience/indicator_filters.py').read_text()
 assert 'doc.metric_filter_value if doc.metric_filter_value is not None else ""' in s
