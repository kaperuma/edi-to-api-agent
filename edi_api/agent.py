"""AI reasoning layer: explains EDI errors and ASN discrepancies, and drafts
a message to the trading partner.

GUARDRAIL: the agent is advisory only. It never sees or returns the mapped
order, and its output is reduced to four short text fields before it leaves
this module. Quantities, prices and parts come only from the deterministic
parser and mapper.
"""
from __future__ import annotations

import json
import os
from typing import Protocol

ADVISORY_FIELDS = ("summary", "likely_cause", "suggested_fix", "partner_message")
MAX_FIELD_CHARS = 1200

SYSTEM_PROMPT = """You are an EDI analyst assistant for a manufacturer that receives
ANSI X12 documents from trading partners. You receive validation errors or
ship-notice discrepancies, the offending segments, and the partner's approved
profile. Respond with JSON only, with exactly these keys:
  summary         - one sentence a non-EDI person understands
  likely_cause    - the most probable root cause, citing segment and element
  suggested_fix   - what to change, and who should change it (us or the partner)
  partner_message - a short, polite email to the partner's EDI contact
Rules: never invent quantities, prices or part numbers; never suggest changing
order values without the buyer's confirmation; if unsure, say so."""


class Explainer(Protocol):
    def explain(self, kind: str, findings: list[dict], context: dict) -> dict: ...


def sanitize(advice: dict, source: str) -> dict:
    """Keep only the four advisory text fields, truncated. Anything else the
    model returns (for example a rewritten order) is dropped."""
    clean = {k: str(advice.get(k, ""))[:MAX_FIELD_CHARS] for k in ADVISORY_FIELDS}
    clean["source"] = source
    clean["requires_human_approval"] = True
    return clean


# ---- offline explainer: deterministic templates, no AWS needed -------------
TEMPLATES = {
    "E001": ("The file is not a readable X12 interchange.",
             "The ISA header is missing or not the required 106 characters.",
             "Ask the partner to resend; check their translator's ISA settings."),
    "E002": ("The EDI envelope counts or control numbers do not add up.",
             "{message} ({element}).",
             "Usually a partner translator issue; ask them to regenerate and resend."),
    "E003": ("This is not a purchase order.",
             "{message}.",
             "Route the document to the correct handler."),
    "E004": ("The partner sent a different X12 version than agreed.",
             "{message}.",
             "Confirm the agreed version with the partner."),
    "E005": ("The sender is not an onboarded trading partner.",
             "{message}.",
             "Onboard the partner (draft and approve a profile) before accepting their documents."),
    "E010": ("A segment the partner agreed to send is missing.",
             "{message}.",
             "Ask the partner to include the segment and resend."),
    "E011": ("The order has no ship-to address, so we cannot ship it.",
             "N1*ST is missing; only other N1 qualifiers were sent.",
             "Ask the partner to resend with an N1*ST loop (name, N3 address, N4 city/state/ZIP)."),
    "E020": ("A line has an invalid quantity.",
             "{message}. This often comes from a typo such as the letter O instead of zero.",
             "Ask the buyer to confirm the intended quantity; do not guess it."),
    "E021": ("A line has an invalid price.",
             "{message}.",
             "Ask the partner to correct PO104 and resend."),
    "E022": ("A line uses a unit of measure we do not accept from this partner.",
             "{message}.",
             "Confirm the intended UOM with the buyer, or update the agreement if it changed."),
    "E030": ("The line count in the trailer does not match the order lines.",
             "{message}. A line may have been dropped in transmission.",
             "Ask the partner to confirm the number of lines and resend."),
}
ASN_TEMPLATES = {
    "SHORT_SHIPPED": "{buyer_part}: ordered {ordered}, shipped {shipped}",
    "OVER_SHIPPED": "{buyer_part}: ordered {ordered}, shipped {shipped}",
    "NOT_SHIPPED": "{buyer_part}: ordered {ordered}, nothing shipped",
    "NOT_ON_PO": "{buyer_part}: shipped {shipped} but not on the purchase order",
}


class TemplateExplainer:
    def explain(self, kind: str, findings: list[dict], context: dict) -> dict:
        po = context.get("po_number") or "your recent order"
        contact = context.get("partner_name", "team")
        if kind == "asn":
            issues = [ASN_TEMPLATES[f["issue"]].format(**f) for f in findings if f["issue"] in ASN_TEMPLATES]
            body = "; ".join(issues)
            return sanitize({
                "summary": f"Ship notice {context.get('asn_number')} does not match PO {po}.",
                "likely_cause": body,
                "suggested_fix": "Confirm with the warehouse and buyer before receiving; request a corrected 856 or plan a backorder.",
                "partner_message": f"Hello {contact}, ship notice {context.get('asn_number')} for PO {po} differs from the order: {body}. Could you confirm or send a corrected ASN? Thank you.",
            }, "template")

        summaries, causes, fixes = [], [], []
        for f in findings:
            summary, cause, fix = TEMPLATES.get(f["code"], ("Validation error.", "{message}.", "Review the document."))
            summaries.append(summary)
            causes.append(cause.format(**f))
            fixes.append(fix)
        return sanitize({
            "summary": " ".join(dict.fromkeys(summaries)),
            "likely_cause": " ".join(causes),
            "suggested_fix": " ".join(dict.fromkeys(fixes)),
            "partner_message": f"Hello {contact}, we could not process PO {po}: " + " ".join(causes)
                               + " Could you please correct and resend? Thank you.",
        }, "template")


# ---- Bedrock explainer ------------------------------------------------------
class BedrockExplainer:
    def __init__(self, model_id: str | None = None, client=None):
        self.model_id = model_id or os.environ["BEDROCK_MODEL_ID"]
        if client is None:
            import boto3
            client = boto3.client("bedrock-runtime")
        self.client = client
        self.fallback = TemplateExplainer()

    def explain(self, kind: str, findings: list[dict], context: dict) -> dict:
        payload = json.dumps({"kind": kind, "findings": findings, "context": context}, indent=2)
        try:
            resp = self.client.converse(
                modelId=self.model_id,
                system=[{"text": SYSTEM_PROMPT}],
                messages=[{"role": "user", "content": [{"text": payload}]}],
                inferenceConfig={"maxTokens": 800, "temperature": 0},
            )
            text = resp["output"]["message"]["content"][0]["text"]
            text = text[text.find("{"): text.rfind("}") + 1]
            return sanitize(json.loads(text), "bedrock")
        except Exception:
            # Never let the AI layer break order processing.
            return self.fallback.explain(kind, findings, context)


def default_explainer() -> Explainer:
    return BedrockExplainer() if os.environ.get("EXPLAINER") == "bedrock" else TemplateExplainer()
