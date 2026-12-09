"""Draft a trading partner profile from the partner's implementation guide.

    export BEDROCK_MODEL_ID=<a model ID or inference profile enabled in your account>
    python onboarding/draft_profile.py partners/guides/ACMEBUYER_850_guide.md \
        --out partners/drafts/ACMEBUYER.yaml

The output is a DRAFT. An EDI analyst reviews it, then moves the approved
file to partners/<PARTNER_ID>.yaml. Nothing reads from partners/drafts/.
"""
from __future__ import annotations

import argparse
import os
import pathlib

PROMPT = """You are onboarding a new EDI trading partner. Read the implementation
guide and return ONLY a YAML document with these keys:
  partner_id         (ISA sender ID)
  name
  version            (X12 version, e.g. "004010", quoted)
  transaction_sets   (list of strings)
  required_segments  (list; use "N1*ST" style for qualified loops)
  allowed_uom        (list)
  part_qualifiers    (map with keys buyer and vendor)
  contact
  open_questions     (list of anything the guide leaves unclear)
Do not guess values the guide does not state; put them in open_questions."""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("guide", type=pathlib.Path)
    ap.add_argument("--out", required=True, type=pathlib.Path)
    ap.add_argument("--model", default=os.environ.get("BEDROCK_MODEL_ID"))
    args = ap.parse_args()
    if not args.model:
        ap.error("set BEDROCK_MODEL_ID or pass --model")

    import boto3

    resp = boto3.client("bedrock-runtime").converse(
        modelId=args.model,
        system=[{"text": PROMPT}],
        messages=[{"role": "user", "content": [{"text": args.guide.read_text()}]}],
        inferenceConfig={"maxTokens": 1500, "temperature": 0},
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(resp["output"]["message"]["content"][0]["text"])
    print(f"Draft profile written to {args.out}. Review it before approving.")


if __name__ == "__main__":
    main()
