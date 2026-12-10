"""Redaction must not leave fragments of a secret behind.

The subtle failure: a 16-digit card number contains a 12-digit substring and a
6-digit substring, so if the OTP pattern runs first the card is only partly
masked and the remaining digits are stored. These cases pin the order.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.security import redact  # noqa: E402

CASES = [
    ("Share OTP 482913 now", "[OTP]"),
    ("my card is 4111 1111 1111 1111", "[CARD]"),
    ("card 4111111111111111 ok", "[ACCOUNT_OR_CARD]"),  # bare 16 digits: ambiguous
    ("card 4111-1111-1111-1111 ok", "[CARD]"),       # grouped: card-shaped
    ("a/c 123456789012345 ok", "[ACCOUNT_OR_CARD]"),  # bare 15 digits: ambiguous by design
    ("a/c 123456789 ok", "[ACCOUNT]"),
    ("aadhaar 2345 6789 0123 done", "[AADHAAR]"),
    ("pay vedant@okaxis", "[UPI_ID]"),
    ("cvv 123", "cvv 123"),          # 3 digits is not a pattern we mask
]


@pytest.mark.parametrize("raw,token", CASES)
def test_token_present(raw, token):
    assert token in redact(raw)


@pytest.mark.parametrize("raw", [
    "Share OTP 482913 now",
    "my card is 4111 1111 1111 1111",
    "card 4111111111111111 ok",
    "a/c 123456789012345 ok",
    "aadhaar 2345 6789 0123 done",
])
def test_no_long_digit_run_survives(raw):
    """After redaction no run of 4+ digits should remain anywhere."""
    import re
    out = redact(raw)
    assert not re.search(r"\d{4,}", out.replace(" ", "")), out


def test_combined_message_fully_masked():
    raw = ("URGENT: share OTP 482913, transfer to account 123456789012345, "
           "upi id scammer@okhdfc, card 4111 1111 1111 1111, aadhaar 2345 6789 0123")
    out = redact(raw)
    for leak in ["482913", "123456789012345", "scammer@okhdfc", "4111", "2345 6789 0123"]:
        assert leak not in out, f"{leak!r} survived in {out!r}"


def test_empty_and_none():
    assert redact(None) == ""
    assert redact("") == ""
