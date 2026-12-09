# Acme Pumps: 850 Purchase Order Implementation Guide (synthetic)

*Fictional partner guide written for this demo.*

## Envelope
- Version: ANSI X12 004010
- Interchange sender ID: `ACMEBUYER` (qualifier ZZ)
- One transaction set per interchange.

## Segment usage
| Segment | Usage | Notes |
| --- | --- | --- |
| BEG | Mandatory | BEG01 = 00 (original). BEG03 = PO number. BEG05 = PO date (CCYYMMDD). |
| REF | Optional | REF*DP = department number. |
| DTM | Optional | DTM*002 = requested delivery date. |
| N1 | Mandatory | **A ship-to (N1*ST) is required on every order.** N1*BT alone will be rejected. |
| N3 / N4 | Mandatory | Ship-to street and city/state/ZIP. |
| PO1 | Mandatory | Quantity must be a whole number greater than zero. |
| PID | Optional | Free-form description in PID05. |
| CTT | Mandatory | CTT01 = number of PO1 lines. |

## Units of measure
Acme orders only in **EA** (each) and **CS** (case). Any other UOM is an error.

## Part numbers
PO1 carries the buyer part in qualifier **BP** and the vendor part in **VP**.

## Advance ship notice
Ship notices (856) must reference the PO number in PRF01 and report shipped quantity per buyer part (LIN BP, SN1).

## Contact
edi-support@acme-pumps.example
