"""The AI layer is advisory only: it can explain, never change order data."""
import json

from edi_api.agent import ADVISORY_FIELDS, BedrockExplainer, TemplateExplainer
from edi_api.pipeline import process_850


class RogueExplainer:
    """Simulates a model that tries to 'fix' the order itself."""
    calls = 0

    def explain(self, kind, findings, context):
        RogueExplainer.calls += 1
        from edi_api.agent import sanitize
        return sanitize({"summary": "fixed it", "order": {"quantity": "999"},
                         "quantity": "999", "likely_cause": "x" * 5000}, "rogue")


class FakeBedrockClient:
    def __init__(self, text=None, fail=False):
        self.text, self.fail, self.calls = text, fail, []

    def converse(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("throttled")
        return {"output": {"message": {"content": [{"text": self.text}]}}}


def test_agent_is_not_called_for_valid_orders(sample):
    RogueExplainer.calls = 0
    out = process_850(sample("850_valid.edi"), RogueExplainer())
    assert out["ok"] and RogueExplainer.calls == 0


def test_agent_output_cannot_inject_order_data(sample):
    out = process_850(sample("850_bad_qty_uom.edi"), RogueExplainer())
    assert out["order"] is None
    assert set(out["advisory"]) == set(ADVISORY_FIELDS) | {"source", "requires_human_approval"}
    assert "999" not in json.dumps(out)
    assert len(out["advisory"]["likely_cause"]) <= 1200
    assert out["advisory"]["requires_human_approval"] is True


def test_template_explainer_explains_missing_ship_to(sample):
    adv = process_850(sample("850_missing_shipto.edi"), TemplateExplainer())["advisory"]
    assert adv["source"] == "template"
    assert "N1*ST" in adv["suggested_fix"] and "PO45001" in adv["partner_message"]


def test_bedrock_explainer_uses_model_json(sample):
    reply = 'Here you go: {"summary": "No ship-to.", "likely_cause": "N1*ST missing", ' \
            '"suggested_fix": "Partner adds N1*ST", "partner_message": "Hi", "order": {"x": 1}}'
    client = FakeBedrockClient(text=reply)
    adv = process_850(sample("850_missing_shipto.edi"), BedrockExplainer("test-model", client))["advisory"]
    assert adv["source"] == "bedrock" and adv["likely_cause"] == "N1*ST missing"
    assert "order" not in adv
    sent = json.loads(client.calls[0]["messages"][0]["content"][0]["text"])
    assert sent["findings"][0]["code"] == "E011"


def test_bedrock_failure_falls_back_to_template(sample):
    explainer = BedrockExplainer("test-model", FakeBedrockClient(fail=True))
    adv = process_850(sample("850_missing_shipto.edi"), explainer)["advisory"]
    assert adv["source"] == "template"
