from __future__ import annotations
import re
import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.experience.journey_governance import validate_definition
KEY=re.compile(r"^[a-z][a-z0-9_]{1,63}$")
class DocumentJourney(Document):
    def validate(self):
        if not KEY.fullmatch(self.journey_key or ""):
            frappe.throw(_("Journey Key must use lowercase letters, numbers and underscores."))
        report=validate_definition({"key":self.journey_key,"stages":[r.as_dict() for r in self.stages],"transitions":[r.as_dict() for r in self.transitions],"reconnect_policy":self.reconnect_policy})
        if not report["valid"]:
            frappe.throw("<br>".join(_(x["message"]) for x in report["issues"]))
        if not self.is_new():
            previous=frappe.db.get_value(self.doctype,self.name,"version") or 0
            self.version=int(previous)+1
