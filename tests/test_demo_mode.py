"""Demonstration keeps analysis available and hides write controls."""
from streamlit.testing.v1 import AppTest
from pathlib import Path


def test_demo_mode_hides_import_and_save_controls(monkeypatch):
    monkeypatch.setenv('PHOTOLAB_DEMO_MODE', '1')
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / 'app.py', default_timeout=30).run()
    assert not app.exception
    labels = [element.label for element in app.checkbox]
    assert 'Import and save ZIP files' not in labels
    assert 'Show folder import progress' not in labels
    assert 'Save uploaded files to PostgreSQL' not in [b.label for b in app.button]
    assert 'Browse saved catalogue' in labels
