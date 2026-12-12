from types import SimpleNamespace, ModuleType
import sys

frappe_stub = ModuleType("frappe")
frappe_stub.db = SimpleNamespace(exists=lambda *a, **k: True)
frappe_stub.get_all = lambda *a, **k: []
sys.modules.setdefault("frappe", frappe_stub)

from qorg.qorg.experience import journey_route_resolver as resolver


class FakeDoc(dict):
    doctype = "Material Request"
    def __getattr__(self, key):
        try: return self[key]
        except KeyError: raise AttributeError(key)


def definition():
    keys = ["request","process","solicitation","submission","opening","evaluation","award","order","receipt","acceptance","invoice","payment","closure"]
    return {"label":"Procure to Pay","stages":tuple({"key":key,"label":key.title(),"doctype":"Material Request" if key=="request" else key.title(),"kind":"standard"} for key in keys),"transitions":()}


def test_stock_route_is_advisory(monkeypatch):
    monkeypatch.setattr(resolver.frappe.db, "exists", lambda *a, **k: True)
    doc = FakeDoc(material_request_type="Material Issue", items=[])
    result = resolver.resolve_route(doc, "procure_to_pay", definition())
    assert result["route_key"] == "stock_fulfilment"
    assert result["guidance_only"] is True and result["blocking"] is False
    projection = resolver.apply_route_projection(definition(), result)
    assert [x["key"] for x in projection["stages"]] == ["request", "stock_entry"]


def test_asset_route_registers_asset_after_receipt(monkeypatch):
    monkeypatch.setattr(resolver.frappe, "get_all", lambda *a, **k: ["ASSET-ITEM"])
    monkeypatch.setattr(resolver.frappe.db, "exists", lambda *a, **k: True)
    doc = FakeDoc(material_request_type="Purchase", items=[SimpleNamespace(item_code="ASSET-ITEM")])
    result = resolver.resolve_route(doc, "procure_to_pay", definition())
    projection = resolver.apply_route_projection(definition(), result)
    keys = [x["key"] for x in projection["stages"]]
    assert result["route_key"] == "asset_purchase"
    assert keys.index("asset") == keys.index("receipt") + 1


def test_extended_route_is_selected_from_policy_result(monkeypatch):
    monkeypatch.setattr(resolver.frappe, "get_all", lambda *a, **k: [])
    doc = FakeDoc(material_request_type="Purchase", custom_procurement_method="Open Tender", custom_procurement_next_action="Create Procurement Process", custom_procurement_type="Goods", items=[])
    result = resolver.resolve_route(doc, "procure_to_pay", definition())
    assert result["route_key"] == "extended_procurement"
    assert result["confidence"] == "High"
    assert "Open Tender" in result["reason"]


def test_standard_route_is_safe_fallback(monkeypatch):
    monkeypatch.setattr(resolver.frappe, "get_all", lambda *a, **k: [])
    doc = FakeDoc(material_request_type="Purchase", items=[])
    result = resolver.resolve_route(doc, "procure_to_pay", definition())
    assert result["route_key"] == "standard_purchase"
    assert result["reason_code"] == "standard_purchase_fallback"
