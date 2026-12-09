def inject_styles() -> None:
    """Load custom CSS into the Streamlit page."""
    if STYLES_PATH.exists():
        css = STYLES_PATH.read_text(encoding="utf-8")
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
def render_hero(
    title: str = ORGANIZATION_NAME,
    subtitle: str = (
        "Customer Test Request — capture intake details, save permanent "
        "customer records, and generate a filled request form."
    ),
    badge: str = "Quality &amp; Food Safety Testing",
) -> None:
    """Top brand banner for the food testing lab (title only; logo is for PDF/Word)."""
    st.markdown(
        f"""
        <div class="sls-hero">
          <h1>{title}</h1>
          <p>{subtitle}</p>
          <div class="sls-badge">{badge}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
def render_section_title(title: str, hint: str = "", anchor: str = "") -> None:
    """Consistent section heading + optional helper text."""
    anchor_attr = f' id="{anchor}"' if anchor else ""
    st.markdown(
        f'<div class="sls-section-title"{anchor_attr}>{title}</div>',
        unsafe_allow_html=True,
    )
    if hint:
        st.markdown(f'<div class="sls-hint">{hint}</div>', unsafe_allow_html=True)
def render_db_status(ok: bool, message: str) -> None:
    """Show database connectivity status near the top of the page."""
    cls = "sls-status-ok" if ok else "sls-status-err"
    label = "Database connected" if ok else "Database connection failed"
    st.markdown(
        f'<div class="{cls}"><b>{label}</b> — {message}</div>',
        unsafe_allow_html=True,
    )
RECEPTION_TAB_REGISTRATION = "Sample registration"
RECEPTION_TAB_PARAMETERS = "Method of analysis"
RECEPTION_TAB_CUSTOMERS = "Customers"
RECEPTION_TAB_NEW = "New sample registration"
RECEPTION_TAB_EDIT = "Edit existing request"
RECEPTION_TABS = (
    RECEPTION_TAB_REGISTRATION,
    RECEPTION_TAB_PARAMETERS,
    RECEPTION_TAB_CUSTOMERS,
    RECEPTION_TAB_NEW,
    RECEPTION_TAB_EDIT,
)
RECEPTION_MODE_PACKAGES = RECEPTION_TAB_REGISTRATION
RECEPTION_MODE_NEW = RECEPTION_TAB_NEW
RECEPTION_MODE_EDIT = RECEPTION_TAB_EDIT
