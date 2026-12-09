# -*- coding: utf-8 -*-
"""Windows DPAPI secret storage tests."""
import base64
import sys

import pytest

from db_auto_router import secrets_store


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_dpapi_roundtrip_and_prefix():
    secret = 'p@ss"word\\with\nnewline'

    protected = secrets_store.protect_secret(secret)

    assert protected.startswith("dpapi:")
    assert secret not in protected
    assert secrets_store.unprotect_secret(protected) == secret


def test_legacy_plaintext_is_returned_unchanged():
    assert secrets_store.unprotect_secret("legacy-secret") == "legacy-secret"


def test_empty_secret_stays_empty():
    assert secrets_store.protect_secret("") == ""
    assert secrets_store.unprotect_secret("") == ""


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI is Windows-only")
def test_corrupt_dpapi_value_raises_clear_error():
    with pytest.raises(secrets_store.SecretDecryptionError):
        secrets_store.unprotect_secret("dpapi:" + base64.b64encode(b"not-dpapi").decode("ascii"))
