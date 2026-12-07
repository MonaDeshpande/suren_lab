def assign_derived_sample_codes(
    data: TestRequestData,
    existing: TestRequestData | None = None,
) -> None:
    """
    Set sample_code on each non-empty row from lab_code and enumeration order.

    Locked samples (status != pending) keep their stored sample_code on edit.
    """
    existing_by_id: dict[int, SampleRow] = {}
    if existing:
        existing_by_id = {
            s.id: s for s in existing.samples if s.id is not None
        }

    filled = sorted(
        [s for s in data.samples if not s.is_empty()],
        key=lambda s: s.sr_no,
    )
    total = len(filled)
    for index, sample in enumerate(filled, start=1):
        old = existing_by_id.get(sample.id) if sample.id is not None else None
        if old and old.status != "pending":
            sample.sample_code = old.sample_code or ""
        else:
            sample.sample_code = derive_sample_code(
                data.lab_code,
                index=index,
                total=total,
            )
@dataclass
class RequestSummary:
    """Lightweight row for searching existing test requests."""

    request_id: int
    lab_code: str
    request_date: Optional[date]
    customer_name: str
    sample_count: int
    sample_codes: str
