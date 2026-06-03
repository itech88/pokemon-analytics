"""
test_dashboard_smoke.py
Headless smoke tests for every Streamlit page.  No browser required.

Run: python -m pytest test_dashboard_smoke.py -v
"""
import pytest
from pathlib import Path
from streamlit.testing.v1 import AppTest

DASHBOARD = Path(__file__).parent / "dashboard"
PAGES = sorted((DASHBOARD / "pages").glob("*.py"))


def _run(script: Path, timeout: int = 30) -> AppTest:
    at = AppTest.from_file(str(script), default_timeout=timeout)
    at.run()
    return at


def test_home_page():
    at = _run(DASHBOARD / "app.py")
    assert not at.exception, f"Home page raised: {at.exception}"


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.stem)
def test_dashboard_page(page: Path):
    at = _run(page)
    assert not at.exception, f"{page.name} raised: {at.exception}"
