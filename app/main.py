"""Run from the project root with python -m streamlit run app/main.py."""

import streamlit as st

from app.components.shell import dashboard, navigation, preview
from app.config import workbook_path
from app.services.workspace import workbook_status


def main() -> None:
    st.set_page_config(page_title="RetainIQ", page_icon="📈", layout="wide")
    status = workbook_status(workbook_path())
    page = navigation(status)
    st.title(page)
    if page == "Dashboard":
        dashboard()
    else:
        preview(page)


if __name__ == "__main__":
    main()
