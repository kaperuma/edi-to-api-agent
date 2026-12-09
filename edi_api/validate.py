"""Deterministic validation of an 850 against X12 envelope rules and the
partner's approved profile. Returns a list of error dicts; empty = valid."""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from edi_api.partners import PartnerProfile
from edi_api.x12 import Interchange, Segment


def _err(code: str, message: str, seg: Segment | None = None, element: str = "") -> dict:
    return {
        "code": code,
        "message": message,
        "segment": seg.raw if seg else "",
        "position": seg.position if seg else None,
        "element": element,
    }


def validate_envelope(ic: Interchange) -> list[dict]:
    errors = []
    isa, iea = ic.first("ISA"), ic.first("IEA")
    gs, ge = ic.first("GS"), ic.first("GE")
    st, se = ic.transaction[0], ic.transaction[-1]

    if not iea or iea.el(2) != isa.el(13):
        errors.append(_err("E002", "IEA02 control number does not match ISA13", iea, "IEA02"))
    if not gs or not ge or ge.el(2) != gs.el(6):
        errors.append(_err("E002", "GE02 control number does not match GS06", ge, "GE02"))
    if se.el(2) != st.el(2):
        errors.append(_err("E002", "SE02 control number does not match ST02", se, "SE02"))
    if se.el(1) != str(len(ic.transaction)):
        errors.append(_err(
            "E002",
            f"SE01 says {se.el(1)} segments but the transaction set has {len(ic.transaction)}",
            se, "SE01"))
    return errors


def validate_850(ic: Interchange, profile: PartnerProfile) -> list[dict]:
    errors = validate_envelope(ic)
    st = ic.transaction[0]
    gs = ic.first("GS")

    if st.el(1) != "850":
        return errors + [_err("E003", f"Expected an 850, got {st.el(1)}", st, "ST01")]
    if gs and gs.el(8) != profile.version:
        errors.append(_err("E004", f"Partner trades version {profile.version}, received {gs.el(8)}", gs, "GS08"))

    body = ic.transaction
    for req in profile.required_segments:
        tag, _, qual = req.partition("*")
        present = any(s.tag == tag and (not qual or s.el(1) == qual) for s in body)
        if not present:
            if req == "N1*ST":
                errors.append(_err("E011", "No ship-to (N1*ST) on the order; partner requires one"))
            else:
                errors.append(_err("E010", f"Required segment {req} is missing"))

    po1s = [s for s in body if s.tag == "PO1"]
    for seg in po1s:
        try:
            qty = Decimal(seg.el(2))
            if qty <= 0 or qty != qty.to_integral_value():
                raise InvalidOperation
        except InvalidOperation:
            errors.append(_err("E020", f"Line {seg.el(1)}: quantity '{seg.el(2)}' is not a whole number above zero", seg, "PO102"))
        if seg.el(3) not in profile.allowed_uom:
            errors.append(_err("E022", f"Line {seg.el(1)}: unit of measure '{seg.el(3)}' not allowed (allowed: {', '.join(profile.allowed_uom)})", seg, "PO103"))
        try:
            if Decimal(seg.el(4)) < 0:
                raise InvalidOperation
        except InvalidOperation:
            errors.append(_err("E021", f"Line {seg.el(1)}: unit price '{seg.el(4)}' is invalid", seg, "PO104"))

    ctt = next((s for s in body if s.tag == "CTT"), None)
    if ctt and ctt.el(1) != str(len(po1s)):
        errors.append(_err("E030", f"CTT01 says {ctt.el(1)} lines but the order has {len(po1s)} PO1 lines", ctt, "CTT01"))
    return errors
