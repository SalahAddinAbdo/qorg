from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/workspace_presentation_v239.js').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
def test_assets_are_v239():
 assert 'workspace_presentation_v239.js' in HOOKS and 'workspace_presentation_v239.css' in HOOKS
 assert 'workspace_presentation_v238.js' not in HOOKS
def test_document_views_are_rejected_as_whole_routes():
 assert 'if(!r.length||blocked.has(r[0]))return[]' in JS
 for view in ('Form','List','Tree','Calendar','Kanban','query-report','Report'): assert f'"{view}"' in JS
def test_only_exact_workspace_home_key_is_requested():
 assert 'const routeKey=r[r.length-1]' in JS
 assert 'r.slice().reverse()' not in JS
 assert 'path.slice().reverse()' not in JS
def test_native_workspaces_route_remains_supported():
 assert 'if(r[0]==="Workspaces")return r[1]?[r[1]]:[]' in JS
def test_schedule_stops_outside_workspace_home():
 assert 'cleanup();if(!candidates().length)return' in JS
