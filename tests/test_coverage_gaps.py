"""Tests for the Safe Harbor gaps found in the November 2026 coverage audit.

Each test names the §164.514(b)(2)(i) category it defends. These are the cases
the README's coverage table cites, so they are the thing that keeps the table
honest: if one of these regresses, the table is lying.
"""
from __future__ import annotations

import pytest

from phi_scrubber.detectors.regex_detectors import detect_age_over_89, detect_id
from phi_scrubber.scrubber import Scrubber


def scrub(text: str) -> str:
    return Scrubber(use_ner=False).scrub(text, patient_id="pt_001").text


# --------------------------------------------------------------------------
# (C) Ages over 89 must be aggregated, not left exact
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text,phrase", [
    ("a 91-year-old female", "91-year-old"),
    ("Patient is 93 years old", "93 years old"),
    ("90-year-old man", "90-year-old"),
    ("The 102-year-old was admitted", "102-year-old"),
    ("patient is 95 yrs old", "95 yrs old"),
])
def test_age_over_89_is_removed(text, phrase):
    out = scrub(text)
    assert "[AGE_90_OR_ABOVE]" in out
    # The exact phrase must be gone. Checking bare digits would be a false
    # failure, since the tag itself contains "90".
    assert phrase not in out


@pytest.mark.parametrize("text", [
    "a 54-year-old male",
    "an 89-year-old patient",
    "a 9-year-old child",
    "2-year-old history of asthma",
])
def test_age_89_and_under_is_kept(text):
    """Safe Harbor only requires aggregation above 89. Removing younger ages
    would destroy clinical meaning for no compliance benefit."""
    assert "[AGE_90_OR_ABOVE]" not in scrub(text)


def test_age_detector_returns_no_spans_for_plain_numbers():
    assert detect_age_over_89("Give 90 mg daily") == []
    assert detect_age_over_89("90 units") == []


# --------------------------------------------------------------------------
# (L) Vehicle identifiers and licence plates
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text,secret", [
    ("VIN: 1HGCM82633A004352", "1HGCM82633A004352"),
    ("Vehicle ID: 4Y1SL65848Z411439", "4Y1SL65848Z411439"),
    ("Plate: ABC1234", "ABC1234"),
    ("License Plate: MD ABC1234", "ABC1234"),
])
def test_vehicle_identifiers_are_removed(text, secret):
    assert secret not in scrub(text)


# --------------------------------------------------------------------------
# (M) Device identifiers and serial numbers
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text,secret", [
    ("Serial: SN-4471-X", "SN-4471-X"),
    ("Serial Number: AB1234567", "AB1234567"),
    ("Device ID: PM-0099-44", "PM-0099-44"),
    ("Pacemaker serial 7781234X", "7781234X"),
])
def test_device_serials_are_removed(text, secret):
    assert secret not in scrub(text)


# --------------------------------------------------------------------------
# (E) Fax — already caught by the phone pattern; pinned so the table can cite it
# --------------------------------------------------------------------------

def test_fax_number_is_removed():
    assert "555-0199" not in scrub("Fax: (301) 555-0199")


# --------------------------------------------------------------------------
# (A) Names — the anchored detector must survive a colon and a courtesy title
# --------------------------------------------------------------------------

def test_patient_label_with_colon_is_anchored():
    """'Patient: Mr. John Adeyemi' leaked the whole name before the audit,
    because the prefix pattern required whitespace straight after 'Patient'."""
    out = scrub("Patient: Mr. John Adeyemi")
    assert "John" not in out
    assert "Adeyemi" not in out


def test_courtesy_title_anchors_a_name():
    out = scrub("Mr. Adeyemi is a 54-year-old male")
    assert "Adeyemi" not in out


def test_courtesy_title_keeps_the_title_visible():
    """The title carries no identity on its own and keeps the note readable."""
    out = scrub("Patient: Mr. John Adeyemi")
    assert out.startswith("Patient: Mr.")


def test_hard_stop_still_bounds_the_name():
    """Regression guard: the title prefix must not let the name run into prose."""
    out = scrub("Mr. Adeyemi was discharged in stable condition")
    assert "discharged in stable condition" in out


# --------------------------------------------------------------------------
# Existing labelled-ID behaviour must not regress
# --------------------------------------------------------------------------

def test_existing_mrn_label_still_captures_payload_only():
    spans = detect_id("MRN: 8842193")
    assert len(spans) == 1
    assert spans[0].original == "8842193"
