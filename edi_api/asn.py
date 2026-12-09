"""Deterministic 856 ASN vs 850 PO reconciliation."""
from __future__ import annotations

from decimal import Decimal

from edi_api.partners import PartnerProfile
from edi_api.x12 import Interchange


def shipped_by_part(asn: Interchange, profile: PartnerProfile) -> tuple[str, str, dict]:
    buyer_q = profile.part_qualifiers["buyer"]
    bsn = next(s for s in asn.transaction if s.tag == "BSN")
    prf = next((s for s in asn.transaction if s.tag == "PRF"), None)
    shipped: dict[str, Decimal] = {}
    part = None
    for seg in asn.transaction:
        if seg.tag == "LIN":
            ids = {seg.el(i): seg.el(i + 1) for i in range(2, len(seg.elements), 2)}
            part = ids.get(buyer_q)
        elif seg.tag == "SN1" and part:
            shipped[part] = shipped.get(part, Decimal("0")) + Decimal(seg.el(2))
    return bsn.el(2), (prf.el(1) if prf else ""), shipped


def reconcile(order: dict, asn: Interchange, profile: PartnerProfile) -> dict:
    asn_number, asn_po, shipped = shipped_by_part(asn, profile)
    ordered = {ln["buyer_part"]: Decimal(ln["quantity"]) for ln in order["lines"]}

    lines = []
    for part, qty in ordered.items():
        sent = shipped.get(part, Decimal("0"))
        issue = ("OK" if sent == qty else "NOT_SHIPPED" if sent == 0
                 else "SHORT_SHIPPED" if sent < qty else "OVER_SHIPPED")
        lines.append({"buyer_part": part, "ordered": str(qty), "shipped": str(sent), "issue": issue})
    for part, sent in shipped.items():
        if part not in ordered:
            lines.append({"buyer_part": part, "ordered": "0", "shipped": str(sent), "issue": "NOT_ON_PO"})

    po_match = asn_po == order["po_number"]
    clean = po_match and all(ln["issue"] == "OK" for ln in lines)
    return {
        "po_number": order["po_number"],
        "asn_number": asn_number,
        "asn_po_reference": asn_po,
        "po_reference_matches": po_match,
        "status": "MATCH" if clean else "DISCREPANCY",
        "lines": lines,
    }
