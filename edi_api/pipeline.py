"""Orchestration: deterministic path first, AI only on failures."""
from __future__ import annotations

from edi_api.agent import Explainer, TemplateExplainer
from edi_api.asn import reconcile
from edi_api.map_850 import map_850
from edi_api.partners import load_profile
from edi_api.validate import validate_850
from edi_api.x12 import X12Error, parse


def _failure(errors: list[dict], explainer: Explainer, context: dict) -> dict:
    return {"ok": False, "order": None, "errors": errors,
            "advisory": explainer.explain("850", errors, context)}


def process_850(raw: str, explainer: Explainer | None = None, partner_dir=None) -> dict:
    explainer = explainer or TemplateExplainer()
    try:
        ic = parse(raw)
    except X12Error as exc:
        err = {"code": exc.code, "message": exc.message, "segment": "", "position": None, "element": ""}
        return _failure([err], explainer, {})

    sender = ic.first("ISA").el(6)
    profile = load_profile(sender, partner_dir) if partner_dir else load_profile(sender)
    if profile is None:
        err = {"code": "E005", "message": f"No approved partner profile for sender '{sender}'",
               "segment": ic.first("ISA").raw, "position": 1, "element": "ISA06"}
        return _failure([err], explainer, {"sender": sender})

    beg = ic.first("BEG")
    context = {"po_number": beg.el(3) if beg else None, "partner_name": profile.name,
               "partner_contact": profile.contact, "allowed_uom": profile.allowed_uom}
    errors = validate_850(ic, profile)
    if errors:
        return _failure(errors, explainer, context)
    return {"ok": True, "order": map_850(ic, profile), "errors": [], "advisory": None}


def reconcile_asn(po_raw: str, asn_raw: str, explainer: Explainer | None = None, partner_dir=None) -> dict:
    explainer = explainer or TemplateExplainer()
    po = process_850(po_raw, explainer, partner_dir)
    if not po["ok"]:
        return {"ok": False, "result": None, "errors": po["errors"], "advisory": po["advisory"]}

    profile = load_profile(po["order"]["sender"], partner_dir) if partner_dir else load_profile(po["order"]["sender"])
    try:
        asn = parse(asn_raw)
    except X12Error as exc:
        err = {"code": exc.code, "message": exc.message, "segment": "", "position": None, "element": ""}
        return {"ok": False, "result": None, "errors": [err],
                "advisory": explainer.explain("850", [err], {})}

    result = reconcile(po["order"], asn, profile)
    advisory = None
    if result["status"] != "MATCH":
        findings = [ln for ln in result["lines"] if ln["issue"] != "OK"]
        advisory = explainer.explain("asn", findings, {
            "po_number": result["po_number"], "asn_number": result["asn_number"],
            "partner_name": profile.name})
    return {"ok": True, "result": result, "errors": [], "advisory": advisory}
