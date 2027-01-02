"""First-paint configuration for Frappe's native login page."""
from __future__ import annotations

import json



def update_login_context(context):
    """Embed only the public login configuration in the native page head.

    A disabled theme never hides native login. Missing settings/failed assets
    must fail open, and the authentication handlers remain Frappe's own.
    """
    path = str(context.get("path") or context.get("route") or "").strip("/")
    if path != "login":
        return
    try:
        from qorg.qorg.design_system.api import get_login_experience
        from qorg.qorg.design_system.service import get_local_font_faces
        config = get_login_experience()
        config["local_font_faces"] = get_local_font_faces()
        payload = json.dumps(config, ensure_ascii=False, default=str).replace(
            "&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e").replace(
            "\u2028", "\\u2028").replace("\u2029", "\\u2029")
    except Exception:
        # Login must remain reachable even during installation or migration.
        return
    context["no_cache"] = True
    head = (
        '<script type="application/json" id="qorg-login-bootstrap">' + payload + '</script>'
        '<style>html[data-qorg-login-pending="1"] body{opacity:0!important;pointer-events:none!important}</style>'
        '<script>(function(){try{var c=JSON.parse(document.getElementById("qorg-login-bootstrap").textContent);'
        'if(c.enable_login_experience===1||c.enable_login_experience==="1"||c.enable_login_experience===true){'
        'var r=document.documentElement;r.dataset.qorgLoginPending="1";'
        'setTimeout(function(){delete r.dataset.qorgLoginPending},3000);}}catch(e){}})();</script>'
    )
    context["head_html"] = str(context.get("head_html") or "") + head
