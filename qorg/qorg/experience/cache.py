from __future__ import annotations

import hashlib
import json
import frappe
from frappe.utils import cint

VERSION_KEY = "qorg:experience:config_version"
PAYLOAD_PREFIX = "qorg:experience:v2"


def get_config_version() -> int:
    try:
        return int(frappe.cache().get_value(VERSION_KEY) or 1)
    except Exception:
        return 1


def get_cache_ttl(settings=None) -> int:
    value = cint(getattr(settings, "cache_ttl", 120) or 120)
    return max(60, min(value, 300))


def roles_hash(roles) -> str:
    normalized = "\x1f".join(sorted(set(roles or ())))
    return hashlib.sha256(normalized.encode()).hexdigest()[:16]


def build_payload_cache_key(*, company, user, roles, language, device_class, version=None) -> str:
    parts = [
        PAYLOAD_PREFIX,
        frappe.local.site or "site",
        company or "_",
        user or "Guest",
        roles_hash(roles),
        language or "_",
        device_class or "_",
        str(version or get_config_version()),
    ]
    return ":".join(str(part).replace(":", "_") for part in parts)


def get_cached_payload(key: str):
    try:
        value = frappe.cache().get_value(key)
        if not value:
            return None
        return json.loads(value) if isinstance(value, str) else value
    except Exception:
        return None


def set_cached_payload(key: str, payload: dict, ttl: int):
    try:
        frappe.cache().set_value(key, json.dumps(payload, default=str), expires_in_sec=max(60, min(cint(ttl), 300)))
    except Exception:
        pass


def bump_config_version() -> int:
    version = get_config_version() + 1
    try:
        frappe.cache().set_value(VERSION_KEY, version)
    except Exception:
        pass
    return version


def clear_experience_cache(*, doctype=None, name=None):
    """Version-invalidate configuration payloads and notify open Desk sessions."""
    version = bump_config_version()
    try:
        frappe.publish_realtime(
            "qorg_experience_config_changed",
            {"config_version": version, "doctype": doctype, "name": name},
            after_commit=True,
        )
    except Exception:
        pass
    return version
