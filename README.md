# EDI-to-API Agent: Deterministic Translation, AI Where Judgment Is Needed

[![tests](https://github.com/kaperuma/edi-to-api-agent/actions/workflows/tests.yml/badge.svg)](https://github.com/kaperuma/edi-to-api-agent/actions/workflows/tests.yml)

Many manufacturers and distributors on IBM i still receive orders as ANSI X12 EDI. This project puts a clean JSON API in front of that flow and uses AI only for the slow, manual parts of EDI work: **explaining errors, reconciling ship notices, and drafting partner onboarding**.

> All trading partners, part numbers and documents here are **synthetic**, created for this demo.

## The design principle

```mermaid
flowchart LR
    A[Raw X12 850] --> B[Parser<br/>deterministic]
    B --> C[Validator<br/>envelope + partner profile]
    C -->|valid| D[Mapper<br/>deterministic]
    D --> E[JSON order<br/>POST /edi/850 → 200]
    C -->|errors| F[AI agent<br/>advisory only]
    F --> G[422: errors + plain-English<br/>cause, fix, partner email]
    G --> H[Human approves]
```

**Orders are translated deterministically. AI never decides a quantity, price or part.** The agent only runs when something fails. Its output is limited to four text fields and is always marked `requires_human_approval`. Tests prove that a model trying to "fix" an order can't change it.

## What it does

| Capability | How | Where |
| --- | --- | --- |
| Parse X12 | Delimiters read from the 106-character ISA header | `edi_api/x12.py` |
| Validate | Envelope counts and control numbers, plus partner rules (required segments, ship-to, UOM, quantities, CTT line count) | `edi_api/validate.py` |
| 850 → JSON | Header, ship-to, lines, extended amounts, total | `edi_api/map_850.py` |
| 856 vs 850 | Short, over, not shipped, not on PO | `edi_api/asn.py` |
| Explain failures | Amazon Bedrock, with an offline template fallback | `edi_api/agent.py` |
| Onboard partners | AI drafts a partner profile from the implementation guide; an analyst approves | `onboarding/draft_profile.py` |
| API | Lambda + HTTP API: `POST /edi/850`, `POST /edi/856/reconcile` | `edi_api/handler.py`, `template.yaml` |

### Error codes

| Code | Meaning |
| --- | --- |
| E001 | Not a readable interchange (bad ISA) |
| E002 | Envelope mismatch (SE count, control numbers) |
| E003 | Not an 850 |
| E004 | X12 version differs from the partner agreement |
| E005 | Sender is not an onboarded partner |
| E010 | Required segment missing |
| E011 | No ship-to (N1*ST) |
| E020 | Invalid quantity |
| E021 | Invalid price |
| E022 | Unit of measure not allowed for the partner |
| E030 | CTT line count doesn't match the PO1 lines |

## Try it

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

Sample files are in `samples/` (regenerate them with `python tools/build_samples.py`):

| File | Scenario | Result |
| --- | --- | --- |
| `850_valid.edi` | Clean purchase order | 200 with JSON order |
| `850_missing_shipto.edi` | Bill-to only, no ship-to | E011 |
| `850_bad_qty_uom.edi` | Quantity `1O0` (letter O), UOM `BX` | E020, E022 |
| `850_ctt_mismatch.edi` | Trailer says 3 lines, order has 2 | E030 |
| `850_se_count_wrong.edi` | Wrong segment count | E002 |
| `856_asn_short.edi` | Short shipment plus an item not on the PO | DISCREPANCY |

Example advisory for the missing ship-to (offline template mode):
```json
{
  "summary": "The order has no ship-to address, so we cannot ship it.",
  "likely_cause": "N1*ST is missing; only other N1 qualifiers were sent.",
  "suggested_fix": "Ask the partner to resend with an N1*ST loop (name, N3 address, N4 city/state/ZIP).",
  "partner_message": "Hello Acme Pumps (synthetic), we could not process PO PO45001: ...",
  "source": "template",
  "requires_human_approval": true
}
```

## Deploy to AWS (optional)

```bash
sam build
sam deploy --guided                       # offline explanations (default)
sam deploy --parameter-overrides Explainer=bedrock BedrockModelId=<your model ID>
curl -X POST "$API_BASE_URL/edi/850" --data-binary @samples/850_missing_shipto.edi
```

## How this fits an IBM i estate
- The existing translator and ERP keep running. The API sits beside them, so modernization is phased, not a big-bang replacement.
- New channels (portals, CRM, e-commerce) consume clean JSON instead of building their own X12 handling.
- EDI analysts spend less time decoding raw segments and drafting partner emails, and keep final approval.

## What a production version adds
- Step Functions approval flow (Slack or email) before any partner message is sent
- Persisting documents and advisories (S3, DynamoDB) for audit
- More transaction sets (855, 810, 997 generation) and multi-ST interchanges
- AS2 or VAN connectivity in front of the API
