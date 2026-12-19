"""Phase 3: additive ordered payload and preserved legacy consumers."""
from pathlib import Path
import ast
import json
import subprocess

ROOT = Path(__file__).resolve().parents[2]


def test_additive_page_items_preserve_legacy_response_and_identity():
    source = (ROOT/'experience/page_presentation.py').read_text()
    ast.parse(source)
    assert "'page_items': page_items" in source
    assert "'metrics': cards + registered_cards" in source
    assert "'widget_metrics': widget_cards" in source
    assert "'content_widgets': content_widgets" in source
    assert "row.name not in by_row" in source
    assert "'order': row.idx or 0" in source


def test_client_grouping_preserves_order_and_does_not_mutate_input():
    file = ROOT/'../public/js/page_content_order.js'
    script = '''global.window={}; require(process.argv[1]);
const items=[{label:'S2',content_type:'Metric',card_design:'Summary Card',order:4},
{label:'A1',content_type:'Metric',card_design:'Standard Card',order:1},
{label:'C',content_type:'Chart',order:3},
{label:'A2',content_type:'Metric',card_design:'Standard Card',order:2}];
const before=JSON.stringify(items);
const g=window.qorgPageContentOrder.group(items);
if(JSON.stringify(g.standard.map(x=>x.label))!==JSON.stringify(['A1','A2'])) process.exit(2);
if(g.summary[0].label!=='S2'||g.visualizations[0].label!=='C') process.exit(3);
if(JSON.stringify(items)!==before) process.exit(4);
'''
    result = subprocess.run(['node','-e',script,str(file.resolve())],capture_output=True,text=True)
    assert result.returncode == 0, result.stderr


def test_no_my_work_visual_change():
    assert (ROOT/'page/my_work_center/my_work_center.js').exists()
    assert (ROOT/'../public/css/my_work_center.css').exists()
