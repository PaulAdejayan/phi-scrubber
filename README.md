# phi-scrubber

[![CI](https://github.com/PaulAdejayan/phi-scrubber/actions/workflows/ci.yml/badge.svg)](https://github.com/PaulAdejayan/phi-scrubber/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12-blue.svg)](https://www.python.org/downloads/)
[![Tests: 129](https://img.shields.io/badge/tests-129-brightgreen.svg)](#tests)
[![HIPAA Safe Harbor](https://img.shields.io/badge/HIPAA-Safe%20Harbor%20%C2%A7164.514(b)(2)-yellow.svg)](https://www.hhs.gov/hipaa/for-professionals/privacy/special-topics/de-identification/index.html)

Pattern-based + NER-based de-identification of clinical free-text, aligned with **HIPAA Safe Harbor Method (45 CFR §164.514(b)(2))**.

> **⚠️ This tool implements pattern-based + NER-based detection aligned with HIPAA Safe Harbor Method (§164.514(b)(2)). It does NOT satisfy the "no actual knowledge" clause on its own — a qualified human reviewer is still required for formal Safe Harbor compliance. It also does NOT implement the Expert Determination Method. Do not use as the sole de-identification control on real PHI without institutional review.**

That paragraph is the most important sentence in this README. Read it twice.

---

## Demo

![phi-scrubber demo](docs/img/demo.svg)

The CLI takes a clinical note, replaces the HIPAA Safe Harbor identifiers it can detect in free text with consistent human-readable tags, and writes a scrubbed copy + an optional audit log. It covers 14 of the 18 Safe Harbor categories, four of them only when the value carries a label. See [Safe Harbor coverage](#safe-harbor-coverage) for the category-by-category table, including what it misses.

---

## Architecture

![phi-scrubber pipeline](docs/img/architecture.svg)

Two detection strategies run in parallel:

1. **Pattern-based (deterministic regex)** — for identifiers with shapes: phone, email, SSN, MRN, dates, ZIP, URL, IP.
2. **Statistical NER (spaCy)** — for identifiers without shapes: people, organizations, geographic entities. Optional — graceful fallback to regex-only if spaCy isn't installed.

A small seed gazetteer (US hospitals + city-state patterns) catches common entities NER often misses.

After detection, three more steps:

- **Span merge** — overlapping detections resolved with longest-match-wins + category priority tiebreak.
- **Tag assigner** — per-document consistency. "Dr. Chen" mentioned five times becomes `[DOCTOR_1]` five times, not five different tags.
- **Date shifter** — per-patient deterministic offset in `[-180, +180]` days seeded by `SHA-256(patient_id)`. Same patient → same offset → admission-to-discharge intervals survive while absolute dates become meaningless.

Replacements applied **right-to-left** so earlier offsets don't shift mid-write.

---

## Install

```bash
git clone https://github.com/PaulAdejayan/phi-scrubber.git
cd phi-scrubber
pip install -e .

# For NER (recommended — adds PERSON / ORG / GPE detection)
pip install -e ".[ner]"
python -m spacy download en_core_web_lg

# For development (tests + linter)
pip install -e ".[dev]"
```

Without spaCy installed, the tool runs in **regex-only mode**: still catches phone, email, SSN, MRN, dates, ZIP, URL, IP — but NOT person/organization/city names. The `[ner]` extra is strongly recommended for real use.

---

## Quick start

```bash
# Try the included sample note
phi-scrubber tests/fixtures/sample_note.txt --patient-id pt_001

# Write to a file + capture audit log
phi-scrubber tests/fixtures/sample_note.txt -o scrubbed.txt --audit audit.json

# Redact dates instead of shifting (loses interval preservation)
phi-scrubber tests/fixtures/sample_note.txt --no-shift-dates

# Force regex-only mode (skip spaCy)
phi-scrubber tests/fixtures/sample_note.txt --no-ner
```

---

## Library use

```python
from phi_scrubber import Scrubber

s = Scrubber()
result = s.scrub(text, patient_id="pt_001")

print(result.text)          # scrubbed text
for span in result.spans:   # what was replaced
    print(span.category, span.original, "->", span.tag)
```

---

## What gets detected

### Pattern-based (deterministic regex)

| Category | Example input | Replacement tag |
|---|---|---|
| Phone | `(301) 555-0123` | `[PHONE]` |
| Email | `pt@example.com` | `[EMAIL]` |
| SSN | `123-45-6789` | `[SSN]` |
| MRN / account / license | `MRN: 8842193` | `[ID]` |
| URL | `https://example.com/path` | `[URL]` |
| IP | `192.168.1.1` | `[IP]` |
| ZIP | `20902` | `[ZIP]` |
| Date | `3/14/2026` | `[DATE_SHIFTED]` (or `[DATE]`) |
| Street address | `1421 Maple Ave` | `[ADDRESS_1]` |
| Age over 89 | `91-year-old` | `[AGE_90_OR_ABOVE]` |

### NER-based (spaCy, optional)

| Category | Example input | Replacement tag |
|---|---|---|
| Person (patient) | `John Adeyemi` | `[PATIENT_1]` |
| Person (doctor) | `Dr. Sarah Chen` | `[DOCTOR_1]` |
| Organization (hospital) | `Shady Grove Medical` | `[HOSPITAL_1]` |
| Geographic entity | `Damascus, MD` | `[CITY]` |

Names are also caught **without** spaCy when anchored by a label or courtesy title — `Pt`, `Patient:`, `Dr.`, `Mr./Mrs./Ms.` — via `phi_scrubber/detectors/anchored_name.py`. An unanchored bare name in running prose needs spaCy.

---

## Safe Harbor coverage

Category-by-category against **§164.514(b)(2)(i)**, verified against the detectors rather than intent. "Labelled" means the value is only found when preceded by a cue such as `MRN:` or `Serial:`.

| | Category | Status | Detector |
|---|---|---|---|
| A | Names | Partial | `anchored_name.py` for labelled/titled names; spaCy NER for the rest. A bare name in prose is missed without spaCy |
| B | Geographic < state | Partial | `detect_address` (street), gazetteer + NER (city/state), `detect_zip`. Lowercase addresses missed |
| C | Dates, age > 89 | Covered | `detect_date` removes dates entirely; `detect_age_over_89` aggregates 90+. Bare year kept, as permitted |
| D | Telephone | Covered | `detect_phone` |
| E | Fax | Covered | `detect_phone` — same pattern, tagged `[PHONE]` |
| F | Email | Covered | `detect_email` |
| G | SSN | Covered | `detect_ssn` |
| H | Medical record | Labelled | `detect_id` — `MRN:`, `Medical Record:` |
| I | Health plan | Labelled | `detect_id` — `Member ID:`, `Health Plan:`, `HPID:` |
| J | Account | Labelled | `detect_id` — `Account:`, `Acct:` |
| K | Certificate / licence | Labelled | `detect_id` — `License:`, `DL#:`, `Certificate:` |
| L | Vehicle / plate | Labelled | `detect_id` — `VIN:`, `Plate:`, `License Plate:` |
| M | Device serial | Labelled | `detect_id` — `Serial:`, `Device ID:` |
| N | URL | Covered | `detect_url` |
| O | IP address | Covered | `detect_ip` — **IPv4 only** |
| P | Biometric identifiers | Out of scope | Not text |
| Q | Full-face photographs | Out of scope | Not text |
| R | Any other unique identifier | Not covered | Open-ended by definition — this is why the "no actual knowledge" clause exists |

**14 of 18 covered, 6 of those only when labelled.** P and Q are not text and cannot be handled by a text tool. R is unbounded by design.

### What happens to dates

Dates are **removed entirely** and replaced with a `[DATE_SHIFTED]` tag (or `[DATE]` with `--no-shift-dates`). This is stricter than Safe Harbor requires — the rule permits the year to survive — and it means **intervals are not preserved in the output**: an admission and a discharge both become the same token.

`phi_scrubber/date_shifter.py` implements per-patient deterministic shifting keyed by `SHA-256(patient_id)`, and is unit-tested, but **the scrubber pipeline does not call it**. `Scrubber.scrub()` accepts `patient_id` and currently only passes it through. If you need interval-preserving shifted dates, use `date_shifter.shift_date_string()` directly against the audit log; wiring it into the pipeline is on the roadmap.

A bare year on its own (`"MI in 2024"`) is left alone, which Safe Harbor permits.

---

## Tests

```bash
pip install -e ".[dev]"
pytest
```

**129 tests: 126 passing, 3 skipped without spaCy.** Coverage:

- Each regex category against canonical and pathological inputs (including phone formats, SSN-vs-phone disambiguation, IP octet validation, ZIP-vs-money disambiguation)
- Span merging (overlapping detections, longest-match wins, category priority tiebreaks)
- Per-document consistent tagging (same name → same tag throughout)
- Date-shift consistency in `date_shifter` itself (same patient → same offset across calls) — the module, which the pipeline does not yet call
- Right-to-left replacement (multiple replacements don't corrupt later spans)
- Integration: full scrub of fixture clinical notes
- Street address true positives, and the clinical phrases that must NOT match (`2 units of insulin`, `Room 4 West`, `5 mg PO daily`, `Dr. Park`)
- Street + city + ZIP on one line each producing their own span
- Ages over 89 aggregated, ages 89 and under left intact
- Vehicle, plate and device serial labels
- spaCy NER tests gracefully **skip** (don't fail) when spaCy isn't installed

---

## Honest limitations

- **No "actual knowledge" filter.** Safe Harbor requires the covered entity to have no actual knowledge that residual info could re-identify. Software can't satisfy that — a human reviewer must.
- **NER recall is imperfect.** spaCy misses unusual names, foreign names, rare hospital names. Build a domain gazetteer if you have one.
- **Date shifting, once wired in, is per-patient.** Across a dataset, statistical attacks correlating shifted dates with other temporal info (medications, lab values) may re-identify. The literature on this is real.
- **No Expert Determination support.** That method requires a statistical expert to certify de-identification — out of scope here.
- **Free-text only.** Structured EHR fields (MRN columns, DOB columns) need a different tool. This is for narrative notes.
- **Unlabelled identifiers are missed.** Categories H–M depend on a cue word. `MRN: 8842193` is caught; a bare `8842193` on its own line is not. A 10-digit bare number is caught, but by the phone pattern, so it is tagged `[PHONE]` — redacted, but miscategorised in the audit log.
- **Lowercase street addresses are missed.** `detect_address` requires a capitalised street name and a street-type suffix (`Ave`, `St`, `Rd`…). That is deliberate: the false positives from a looser pattern — `"2 units of insulin"`, `"Room 4 West"`, `"5 mg PO daily"` — corrupt clinical meaning, which is worse than a documented gap.
- **Dates lose their intervals.** See [What happens to dates](#what-happens-to-dates). The date shifter exists but is not wired into the pipeline.
- **The same person can get two tags.** `Mr. Adeyemi` and `Mr. John Adeyemi` normalise differently, so one patient may appear as both `[PATIENT_1]` and `[PATIENT_2]`. Safe for privacy, lossy for analysis.
- **(P) biometrics and (Q) photographs are out of scope**, and **(R) "any other unique identifying number, characteristic, or code"** is open-ended by definition. No text tool closes R — which is exactly why Safe Harbor also demands the "no actual knowledge" judgement above.

---

## Roadmap

| Version | Adds |
|---|---|
| **v0.1 (MVP, current)** | CLI + 10 regex detectors + anchored names + spaCy NER + per-doc tagging + tests + CI |
| v0.2 | Wire `date_shifter` into the pipeline so intervals survive; FHIR `DocumentReference` adapter; HTML diff viewer |
| v0.3 | Precision/recall evaluation against i2b2/n2c2 de-identification challenge dataset |
| v0.4 | LLM-assisted catch-all for §164.514(b)(2)(R) "other unique identifiers"; multi-language clinical notes |

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for design decisions and [CHANGELOG.md](CHANGELOG.md) for release notes.

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Short version: fork, branch, write tests, run `pytest && ruff check`, open PR. Issues welcome — but **never paste real PHI into bug reports** (use synthetic data from [Synthea](https://github.com/synthetichealth/synthea)).

For security disclosures, see [SECURITY.md](SECURITY.md).

---

## References

- HIPAA Privacy Rule, Safe Harbor Method — [45 CFR §164.514(b)(2)](https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-C/part-164/subpart-E/section-164.514)
- HHS HIPAA Privacy Rule Summary — [hhs.gov](https://www.hhs.gov/hipaa/for-professionals/privacy/laws-regulations/index.html)
- HHS guidance on de-identification methods — [hhs.gov](https://www.hhs.gov/hipaa/for-professionals/privacy/special-topics/de-identification/index.html)
- spaCy NER documentation — [spacy.io](https://spacy.io/usage/linguistic-features#named-entities)
- Synthea synthetic patient generator — [github.com/synthetichealth/synthea](https://github.com/synthetichealth/synthea)
- i2b2 / n2c2 de-identification challenge — [n2c2.dbmi.hms.harvard.edu](https://n2c2.dbmi.hms.harvard.edu/)

---

## License

MIT — see [LICENSE](LICENSE).
