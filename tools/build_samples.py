"""Generate the synthetic X12 sample files in samples/.

Builds the ISA header with exact fixed widths and computes SE segment
counts, so every sample is structurally valid unless it is meant to fail.
All trading partners, parts and addresses are invented.

    python tools/build_samples.py
"""
from __future__ import annotations

import pathlib

OUT = pathlib.Path(__file__).resolve().parent.parent / "samples"
SEP, TERM, COMP = "*", "~", ">"


def isa(sender: str, receiver: str, ctrl: str) -> str:
    fields = ["ISA", "00", " " * 10, "00", " " * 10,
              "ZZ", sender.ljust(15), "ZZ", receiver.ljust(15),
              "261208", "1015", "U", "00401", ctrl.rjust(9, "0"), "0", "T", COMP]
    header = SEP.join(fields)
    assert len(header) == 105, len(header)  # 106 with the terminator
    return header


def interchange(body: list[str], ts_code: str, gs_code: str, ctrl: str = "101",
                se_count_override: int | None = None) -> str:
    st = [f"ST*{ts_code}*0001"] + body
    se_count = len(st) + 1 if se_count_override is None else se_count_override
    segs = [isa("ACMEBUYER", "SUMMITMFG", ctrl),
            f"GS*{gs_code}*ACMEBUYER*SUMMITMFG*20261208*1015*{ctrl}*X*004010",
            *st,
            f"SE*{se_count}*0001",
            f"GE*1*{ctrl}",
            f"IEA*1*{ctrl.rjust(9, '0')}"]
    return TERM.join(segs) + TERM + "\n"


HEADER_850 = ["BEG*00*SA*PO45001**20261208", "REF*DP*042", "DTM*002*20261215"]
SHIP_TO = ["N1*ST*ACME PUMPS DC*92*0042", "N3*1200 INDUSTRIAL BLVD", "N4*DALLAS*TX*75201"]
LINE1 = ["PO1*1*100*EA*12.50**BP*AP-1001*VP*SM-77810", "PID*F****3/4 IN BRASS VALVE"]
LINE2 = ["PO1*2*24*CS*48.00**BP*AP-2040*VP*SM-55102", "PID*F****GASKET KIT"]

SAMPLES = {
    "850_valid.edi": interchange(HEADER_850 + SHIP_TO + LINE1 + LINE2 + ["CTT*2"], "850", "PO"),
    "850_missing_shipto.edi": interchange(
        HEADER_850 + ["N1*BT*ACME PUMPS AP*92*0001"] + LINE1 + LINE2 + ["CTT*2"], "850", "PO"),
    "850_bad_qty_uom.edi": interchange(
        HEADER_850 + SHIP_TO
        + ["PO1*1*1O0*EA*12.50**BP*AP-1001*VP*SM-77810", "PID*F****3/4 IN BRASS VALVE",
           "PO1*2*24*BX*48.00**BP*AP-2040*VP*SM-55102", "PID*F****GASKET KIT"]
        + ["CTT*2"], "850", "PO"),
    "850_ctt_mismatch.edi": interchange(HEADER_850 + SHIP_TO + LINE1 + LINE2 + ["CTT*3"], "850", "PO"),
    "850_se_count_wrong.edi": interchange(
        HEADER_850 + SHIP_TO + LINE1 + LINE2 + ["CTT*2"], "850", "PO", se_count_override=12),
    "856_asn_short.edi": interchange(
        ["BSN*00*SH9001*20261214*1600",
         "HL*1**S", "REF*BM*BOL7781",
         "HL*2*1*O", "PRF*PO45001",
         "HL*3*2*I", "LIN**BP*AP-1001*VP*SM-77810", "SN1**100*EA",
         "HL*4*2*I", "LIN**BP*AP-2040*VP*SM-55102", "SN1**20*CS",
         "HL*5*2*I", "LIN**BP*AP-9999*VP*SM-00000", "SN1**5*EA",
         "CTT*5"], "856", "SH", ctrl="102"),
}

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, text in SAMPLES.items():
        (OUT / name).write_text(text)
        print("wrote", name)
