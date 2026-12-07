"""
ui/reception_parameter_notices.py
---------------------------------
Unread notices when an analyst changes a sample's parameter name.
"""

from __future__ import annotations

import streamlit as st

from services.test_parameters import list_unread_notifications, mark_notification_read


def render_reception_parameter_notices() -> None:
    notes = list_unread_notifications()
    if not notes:
        return
    st.warning(
        f"{len(notes)} parameter name(s) were changed by the analyst. "
        "Open the request under Edit existing request and regenerate the CTR."
    )
    for note in notes:
        with st.container(border=True):
            st.markdown(note["message"])
            if st.button("Mark read", key=f"param_notice_read_{note['id']}"):
                mark_notification_read(int(note["id"]))
                st.rerun()
