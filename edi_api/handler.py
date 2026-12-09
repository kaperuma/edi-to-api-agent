"""AWS Lambda behind API Gateway.

POST /edi/850            body: raw X12 850 text
    200 {"order": {...}}                          valid order as JSON
    422 {"errors": [...], "advisory": {...}}      rejected, with AI explanation

POST /edi/856/reconcile  body: {"po_edi": "<raw 850>", "asn_edi": "<raw 856>"}
    200 {"result": {...}, "advisory": {...}|null}
"""
from __future__ import annotations

import base64
import json

from edi_api.agent import default_explainer
from edi_api.pipeline import process_850, reconcile_asn


def _body(event) -> str:
    body = event.get("body") or ""
    return base64.b64decode(body).decode() if event.get("isBase64Encoded") else body


def _resp(status: int, payload: dict) -> dict:
    return {"statusCode": status, "headers": {"Content-Type": "application/json"},
            "body": json.dumps(payload)}


def lambda_handler(event, context, explainer=None):
    explainer = explainer or default_explainer()
    path = event.get("rawPath") or event.get("path", "")

    if path.endswith("/edi/850"):
        out = process_850(_body(event), explainer)
        if out["ok"]:
            return _resp(200, {"order": out["order"]})
        return _resp(422, {"errors": out["errors"], "advisory": out["advisory"]})

    if path.endswith("/edi/856/reconcile"):
        try:
            req = json.loads(_body(event))
            po_raw, asn_raw = req["po_edi"], req["asn_edi"]
        except (ValueError, KeyError, TypeError):
            return _resp(400, {"error": "body must be JSON with po_edi and asn_edi"})
        out = reconcile_asn(po_raw, asn_raw, explainer)
        if not out["ok"]:
            return _resp(422, {"errors": out["errors"], "advisory": out["advisory"]})
        return _resp(200, {"result": out["result"], "advisory": out["advisory"]})

    return _resp(404, {"error": f"unknown route {path}"})
