import json
import pathlib

import yaml

from edi_api.agent import TemplateExplainer
from edi_api.handler import lambda_handler
from edi_api.partners import REQUIRED_KEYS

ROOT = pathlib.Path(__file__).resolve().parent.parent


def call(path, body):
    resp = lambda_handler({"rawPath": path, "body": body}, None, explainer=TemplateExplainer())
    return resp["statusCode"], json.loads(resp["body"])


def test_post_valid_850_returns_order(sample):
    status, body = call("/edi/850", sample("850_valid.edi"))
    assert status == 200 and body["order"]["total"] == "2402.00"


def test_post_invalid_850_returns_422_with_advisory(sample):
    status, body = call("/edi/850", sample("850_ctt_mismatch.edi"))
    assert status == 422
    assert body["errors"][0]["code"] == "E030" and body["advisory"]["summary"]


def test_reconcile_route(sample):
    payload = json.dumps({"po_edi": sample("850_valid.edi"), "asn_edi": sample("856_asn_short.edi")})
    status, body = call("/edi/856/reconcile", payload)
    assert status == 200 and body["result"]["status"] == "DISCREPANCY"


def test_reconcile_bad_body_and_unknown_route():
    assert call("/edi/856/reconcile", "not json")[0] == 400
    assert call("/nope", "")[0] == 404


def test_approved_profiles_are_complete():
    for path in (ROOT / "partners").glob("*.yaml"):
        data = yaml.safe_load(path.read_text())
        assert REQUIRED_KEYS <= data.keys(), path.name
        assert data["partner_id"] == path.stem
