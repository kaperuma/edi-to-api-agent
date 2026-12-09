"""Deterministic path: parsing, validation, mapping, reconciliation."""
import json
import pathlib

import pytest

from edi_api.pipeline import process_850, reconcile_asn
from edi_api.x12 import X12Error, parse

EXPECTED = pathlib.Path(__file__).parent / "expected"


def test_delimiters_come_from_isa(sample):
    ic = parse(sample("850_valid.edi"))
    assert (ic.element_sep, ic.component_sep, ic.segment_term) == ("*", ">", "~")
    assert [s.tag for s in ic.transaction][:2] == ["ST", "BEG"]


def test_valid_850_maps_to_expected_json(sample):
    out = process_850(sample("850_valid.edi"))
    assert out["ok"] and out["advisory"] is None
    assert out["order"] == json.loads((EXPECTED / "850_valid.json").read_text())


def test_line_breaks_between_segments_are_tolerated(sample):
    raw = sample("850_valid.edi").replace("~", "~\n")
    assert process_850(raw)["ok"]


@pytest.mark.parametrize("name, codes", [
    ("850_missing_shipto.edi", ["E011"]),
    ("850_bad_qty_uom.edi", ["E020", "E022"]),
    ("850_ctt_mismatch.edi", ["E030"]),
    ("850_se_count_wrong.edi", ["E002"]),
])
def test_invalid_850_is_rejected_with_codes(sample, name, codes):
    out = process_850(sample(name))
    assert not out["ok"] and out["order"] is None
    assert [e["code"] for e in out["errors"]] == codes


def test_bad_quantity_points_at_segment_and_element(sample):
    err = next(e for e in process_850(sample("850_bad_qty_uom.edi"))["errors"] if e["code"] == "E020")
    assert err["element"] == "PO102"
    assert err["segment"].startswith("PO1*1*1O0")


def test_unknown_partner_is_rejected(sample):
    raw = sample("850_valid.edi").replace("ACMEBUYER      ", "NEWCUSTOMER    ", 1)
    out = process_850(raw)
    assert [e["code"] for e in out["errors"]] == ["E005"]


def test_truncated_isa_is_rejected():
    with pytest.raises(X12Error) as exc:
        parse("ISA*00*short~")
    assert exc.value.code == "E001"
    assert process_850("garbage")["errors"][0]["code"] == "E001"


def test_asn_reconciliation_flags_short_and_unordered_items(sample):
    out = reconcile_asn(sample("850_valid.edi"), sample("856_asn_short.edi"))
    result = out["result"]
    assert result["status"] == "DISCREPANCY" and result["po_reference_matches"]
    issues = {ln["buyer_part"]: ln["issue"] for ln in result["lines"]}
    assert issues == {"AP-1001": "OK", "AP-2040": "SHORT_SHIPPED", "AP-9999": "NOT_ON_PO"}
    assert "AP-2040" in out["advisory"]["likely_cause"]
