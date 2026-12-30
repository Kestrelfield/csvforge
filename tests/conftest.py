"""Shared fixtures for the Pro test suite.

Pro features look for a license in the CSVFORGE_LICENSE_KEY env var,
then in ~/.csvforge/license.key. Tests stay hermetic either way:
``no_license`` clears the env var and points the license-file lookup at
an empty temp path; ``pro_license`` installs a fresh valid key via the
env var.
"""

import pytest

from csvforge import license as license_mod


@pytest.fixture
def no_license(monkeypatch, tmp_path):
    monkeypatch.delenv(license_mod.ENV_VAR, raising=False)
    missing = tmp_path / "no-license-here.key"
    monkeypatch.setattr(license_mod, "license_file_path", lambda: missing)
    return missing


@pytest.fixture
def pro_license(no_license, monkeypatch):
    key = license_mod.generate_key("buyer@example.com", license_id="test0001",
                                   issued="2026-12-29")
    monkeypatch.setenv(license_mod.ENV_VAR, key)
    return key
