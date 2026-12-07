"""
ui/pending_tests_panel.py
-------------------------
Named tests reception registered that admin still has to customize.
"""

from __future__ import annotations

import streamlit as st

from services.test_methods import (
    list_pending_customizations,
    mark_pending_notifications_read,
    unread_pending_count,
)


def _source_label(sources: list[str]) -> str:
    labels = []
    if "ctr" in sources:
        labels.append("CTR saved")
    if "analyst" in sources:
        labels.append("Analyst opened the sample")
    return ", ".join(labels) if labels else "—"


def render_pending_tests_panel() -> None:
    pending = list_pending_customizations()
    unread = unread_pending_count()
    if unread:
        st.warning(
            f"{unread} named test(s) are waiting for you to customize and validate."
        )
    elif not pending:
        st.caption("No named tests are waiting to be customized.")
        return
    else:
        st.caption("These tests were registered by reception and are not validated yet.")

    for item in pending:
        title = item["test_name"] or "Registered test"
        sample = item["sample_code"] or "—"
        product = item["sample_name"] or "—"
        method = item["method"] or "— no method —"
        with st.container(border=True):
            st.markdown(f"**{title}** · sample `{sample}` · {product}")
            st.caption(f"Method: {method}")
            st.caption(f"Notified by: {_source_label(item['sources'])}")
            read_col, custom_col = st.columns(2)
            with read_col:
                if item["unread"] and st.button(
                    "Mark read",
                    key=f"pending_read_{item['id']}",
                ):
                    mark_pending_notifications_read(item["id"])
                    st.rerun()
            with custom_col:
                if st.button(
                    "Customize",
                    type="primary",
                    key=f"pending_customize_{item['id']}",
                ):
                    st.session_state["cf_pending_link_id"] = item["id"]
                    st.session_state["cf_pending_link_name"] = title
                    st.session_state["cf_applies_to"] = "New test"
                    st.session_state["cf_new_name"] = title
                    st.session_state["cf_new_method"] = item["method"]
                    st.rerun()
