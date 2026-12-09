"""Deterministic 850 -> canonical JSON order. Only called after validation
passes, so every quantity and price here comes straight from the EDI."""
from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from edi_api.partners import PartnerProfile
from edi_api.x12 import Interchange

PURPOSE = {"00": "original", "01": "cancellation", "05": "replace"}
CENTS = Decimal("0.01")


def _date(ccyymmdd: str) -> str | None:
    return datetime.strptime(ccyymmdd, "%Y%m%d").date().isoformat() if ccyymmdd else None


def _money(value: Decimal) -> str:
    return str(value.quantize(CENTS, rounding=ROUND_HALF_UP))


def map_850(ic: Interchange, profile: PartnerProfile) -> dict:
    isa = ic.first("ISA")
    body = ic.transaction
    beg = next(s for s in body if s.tag == "BEG")
    order = {
        "po_number": beg.el(3),
        "purpose": PURPOSE.get(beg.el(1), beg.el(1)),
        "order_type": beg.el(2),
        "order_date": _date(beg.el(5)),
        "requested_delivery": None,
        "department": None,
        "sender": isa.el(6),
        "receiver": isa.el(8),
        "control_number": isa.el(13),
        "ship_to": None,
        "lines": [],
        "total": "0.00",
    }

    buyer_q, vendor_q = profile.part_qualifiers["buyer"], profile.part_qualifiers["vendor"]
    current_n1 = None
    total = Decimal("0")
    for seg in body:
        if seg.tag == "REF" and seg.el(1) == "DP":
            order["department"] = seg.el(2)
        elif seg.tag == "DTM" and seg.el(1) == "002":
            order["requested_delivery"] = _date(seg.el(2))
        elif seg.tag == "N1":
            current_n1 = seg.el(1)
            if current_n1 == "ST":
                order["ship_to"] = {"name": seg.el(2), "location_code": seg.el(4),
                                    "address": None, "city": None, "state": None, "postal_code": None}
        elif seg.tag == "N3" and current_n1 == "ST":
            order["ship_to"]["address"] = seg.el(1)
        elif seg.tag == "N4" and current_n1 == "ST":
            order["ship_to"].update(city=seg.el(1), state=seg.el(2), postal_code=seg.el(3))
        elif seg.tag == "PO1":
            current_n1 = None
            qty, price = Decimal(seg.el(2)), Decimal(seg.el(4))
            ids = {seg.el(i): seg.el(i + 1) for i in range(6, len(seg.elements), 2)}
            extended = qty * price
            total += extended
            order["lines"].append({
                "line": int(seg.el(1)),
                "quantity": str(qty),
                "uom": seg.el(3),
                "unit_price": _money(price),
                "buyer_part": ids.get(buyer_q),
                "vendor_part": ids.get(vendor_q),
                "description": None,
                "extended": _money(extended),
            })
        elif seg.tag == "PID" and order["lines"]:
            order["lines"][-1]["description"] = seg.el(5)
    order["total"] = _money(total)
    return order
