"""Reception multi-sample panel titles stay collapsed only when several rows are filled."""

from ui.components import sample_panel_title, sample_panels_collapsed


def test_panel_title_includes_batch_and_quantity():
    assert (
        sample_panel_title(2, name="Jaggery", batch="B12", qty="500 g")
        == "Sr. No. 2 — Jaggery · Batch B12 · 500 g"
    )


def test_panel_title_uses_unnamed_when_name_is_blank():
    assert sample_panel_title(1, name="  ") == "Sr. No. 1 — (unnamed)"


def test_panels_collapse_only_for_more_than_one_sample():
    assert sample_panels_collapsed(0) is False
    assert sample_panels_collapsed(1) is False
    assert sample_panels_collapsed(3) is True
