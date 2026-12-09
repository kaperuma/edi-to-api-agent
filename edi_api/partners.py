"""Approved trading partner profiles, keyed by ISA sender ID."""
from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass

import yaml

DEFAULT_DIR = pathlib.Path(os.environ.get(
    "PARTNER_DIR", pathlib.Path(__file__).resolve().parent.parent / "partners"))

REQUIRED_KEYS = {"partner_id", "name", "version", "transaction_sets",
                 "required_segments", "allowed_uom", "part_qualifiers"}


@dataclass(frozen=True)
class PartnerProfile:
    partner_id: str
    name: str
    version: str
    transaction_sets: list
    required_segments: list
    allowed_uom: list
    part_qualifiers: dict
    contact: str = ""


def load_profile(partner_id: str, directory: pathlib.Path = DEFAULT_DIR) -> PartnerProfile | None:
    path = directory / f"{partner_id}.yaml"
    if not path.is_file():
        return None
    data = yaml.safe_load(path.read_text())
    missing = REQUIRED_KEYS - data.keys()
    if missing:
        raise ValueError(f"profile {path.name} missing keys: {sorted(missing)}")
    return PartnerProfile(**{k: data[k] for k in REQUIRED_KEYS}, contact=data.get("contact", ""))
