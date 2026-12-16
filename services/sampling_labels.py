"""Reception sampling choices printed on final reports."""

from __future__ import annotations

SAMPLE_DRAWN_BY_UNSPECIFIED = "--"
SAMPLE_DRAWN_BY_CUSTOMER = "Customer"
SAMPLING_DONE_BY_UNSPECIFIED = "--"
SAMPLING_DONE_BY_LAB = "Laboratory Representative"


def report_sample_drawn_by(
    sample_drawn_by: str | None, sampling_by_lab: bool | None
) -> str:
    """Name Reception stored. A blank name with the old explicit No is Customer."""
    named = (sample_drawn_by or "").strip()
    if named.lower() == SAMPLE_DRAWN_BY_CUSTOMER.lower():
        return SAMPLE_DRAWN_BY_CUSTOMER
    if named == SAMPLE_DRAWN_BY_UNSPECIFIED:
        return SAMPLE_DRAWN_BY_UNSPECIFIED
    if not named and sampling_by_lab is False:
        return SAMPLE_DRAWN_BY_CUSTOMER
    if not named:
        return SAMPLE_DRAWN_BY_UNSPECIFIED
    return named


def report_sampling_done_by(sampling_by_lab: bool | None) -> str:
    """Laboratory Representative when Reception chose it, otherwise --."""
    if sampling_by_lab is True:
        return SAMPLING_DONE_BY_LAB
    return SAMPLING_DONE_BY_UNSPECIFIED
