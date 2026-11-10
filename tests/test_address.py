"""Street address detection — Safe Harbor §164.514(b)(2)(i)(B).

False positives matter more than misses here. A de-identifier that mangles
"2 units of insulin" into a tag is worse than one with a documented gap, so
the negative cases below are the real specification.
"""
from __future__ import annotations

import pytest

from phi_scrubber.detectors.regex_detectors import detect_address
from phi_scrubber.scrubber import Scrubber


def cats(text: str) -> list[str]:
    return [s.category for s in detect_address(text)]


def matched(text: str) -> list[str]:
    return [s.original for s in detect_address(text)]


# --------------------------------------------------------------------------
# Must redact
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("Address: 1421 Maple Ave, Damascus, MD 20872", "1421 Maple Ave"),
    ("22 W Franklin St Apt 3B", "22 W Franklin St Apt 3B"),
    ("Lives at 412 Elm Street.", "412 Elm Street"),
    ("100 Main St.", "100 Main St"),
    ("7 Saint Pauls Court", "7 Saint Pauls Court"),
    ("1600 Pennsylvania Avenue", "1600 Pennsylvania Avenue"),
    ("45 Oak Ridge Rd Suite 200", "45 Oak Ridge Rd Suite 200"),
    ("8921 Georgia Ave Unit 12", "8921 Georgia Ave Unit 12"),
])
def test_detects_street_addresses(text, expected):
    found = matched(text)
    assert found, f"no address found in {text!r}"
    assert found[0] == expected


def test_category_is_address():
    assert cats("1421 Maple Ave") == ["ADDRESS"]


# --------------------------------------------------------------------------
# Must NOT redact — clinical text that merely looks address-shaped
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text", [
    "2 units of insulin",
    "Room 4 West",
    "5 mg PO daily",
    "Dr. Park reviewed the chart",          # Dr as title, not Drive
    "Patient took 2 tablets by mouth",
    "Give 10 mL via NG tube",
    "Pain 7 out of 10",
    "Seen in Bed 3 North",
    "3 days post-op",
    "Follow up in 2 weeks",
    "BP 120 over 80",
    "Dropped 4 lbs since last visit",
])
def test_does_not_match_clinical_prose(text):
    assert matched(text) == [], f"false positive on {text!r}"


# --------------------------------------------------------------------------
# Interaction with the other geographic detectors
# --------------------------------------------------------------------------

def test_street_city_and_zip_are_separate_spans():
    """Street, city and ZIP on one line must each get their own span, and the
    merge step must not swallow one inside another."""
    text = "Address: 1421 Maple Ave, Damascus, MD 20872"
    result = Scrubber(use_ner=False).scrub(text, patient_id="pt_001")
    found = {s.category for s in result.spans}
    assert {"ADDRESS", "CITY", "ZIP"} <= found, f"got {found}"
    assert "1421" not in result.text
    assert "Maple" not in result.text
    assert "20872" not in result.text


def test_house_number_not_mistaken_for_zip():
    result = Scrubber(use_ner=False).scrub("1421 Maple Ave", patient_id="pt_001")
    assert [s.category for s in result.spans] == ["ADDRESS"]


def test_address_tag_is_numbered_like_the_browser_demo():
    result = Scrubber(use_ner=False).scrub("1421 Maple Ave", patient_id="pt_001")
    assert result.spans[0].tag == "[ADDRESS_1]"


def test_two_distinct_addresses_get_distinct_tags():
    text = "Home 1421 Maple Ave. Work 55 Oak Street."
    result = Scrubber(use_ner=False).scrub(text, patient_id="pt_001")
    tags = [s.tag for s in result.spans if s.category == "ADDRESS"]
    assert tags == ["[ADDRESS_1]", "[ADDRESS_2]"]
