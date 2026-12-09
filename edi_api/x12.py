"""Deterministic X12 tokenizer.

Delimiters are read from the fixed-width ISA header, as real translators do:
element separator = ISA position 4, component separator = position 105,
segment terminator = position 106.
"""
from __future__ import annotations

from dataclasses import dataclass, field


class X12Error(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class Segment:
    tag: str
    elements: list[str]          # elements[0] is the first data element (XX01)
    position: int                # 1-based position in the interchange
    raw: str

    def el(self, n: int) -> str:
        """Return data element n (1-based, like BEG03), or '' if absent."""
        return self.elements[n - 1].strip() if 0 < n <= len(self.elements) else ""


@dataclass
class Interchange:
    segments: list[Segment]
    element_sep: str
    segment_term: str
    component_sep: str
    transaction: list[Segment] = field(default_factory=list)  # ST..SE inclusive

    def find(self, tag: str) -> list[Segment]:
        return [s for s in self.segments if s.tag == tag]

    def first(self, tag: str) -> Segment | None:
        found = self.find(tag)
        return found[0] if found else None


def parse(raw: str) -> Interchange:
    text = raw.replace("\r", "").replace("\n", "")
    if not text.startswith("ISA") or len(text) < 106:
        raise X12Error("E001", "Interchange does not start with a complete 106-character ISA header")

    element_sep, component_sep, segment_term = text[3], text[104], text[105]
    if len(text[:105].split(element_sep)) != 17:
        raise X12Error("E001", "ISA header does not have 16 data elements")

    segments: list[Segment] = []
    for pos, chunk in enumerate((c.strip() for c in text.split(segment_term)), start=1):
        if not chunk:
            continue
        parts = chunk.split(element_sep)
        segments.append(Segment(parts[0], parts[1:], len(segments) + 1, chunk))

    ic = Interchange(segments, element_sep, segment_term, component_sep)
    st_idx = [i for i, s in enumerate(segments) if s.tag == "ST"]
    se_idx = [i for i, s in enumerate(segments) if s.tag == "SE"]
    if len(st_idx) != 1 or len(se_idx) != 1 or se_idx[0] < st_idx[0]:
        raise X12Error("E002", "Expected exactly one ST...SE transaction set in this demo")
    ic.transaction = segments[st_idx[0]: se_idx[0] + 1]
    return ic
