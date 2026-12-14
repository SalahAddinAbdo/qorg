from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/qorg_smart_desktop_v249.js').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
def test_assets_are_v249():
 assert 'qorg_smart_desktop_v249.js' in HOOKS and 'qorg_smart_desktop_v249.css' in HOOKS
 assert 'qorg_smart_desktop_v245.js' not in HOOKS
def test_context_recognizes_already_mounted_grid():
 assert 'activeRoot?.isConnected&&movedGrid?.isConnected&&document.getElementById(ID)' in JS
 assert 'mounted:true' in JS and 'mounted:false' in JS
def test_observer_does_not_remount_provisional_surface():
 assert 'if(!ctx.mounted){document.documentElement.classList.add(PENDING);mount(ctx,cached()||provisional())}' in JS
def test_cache_and_runtime_version_bumped():
 assert 'qorg.desktop.home.v249' in JS and 'version:"2.4.14"' in JS
def test_context_no_longer_depends_only_on_native_grid_lookup():
 mounted=JS.index('activeRoot?.isConnected')
 native=JS.index('const g=grid()')
 assert mounted < native
