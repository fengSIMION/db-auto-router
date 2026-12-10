# -*- coding: utf-8 -*-
"""Windows DPAPI-backed secret storage with legacy plaintext compatibility."""
from __future__ import annotations

import base64
import ctypes
import sys
from ctypes import wintypes

PREFIX = "dpapi:"
CRYPTPROTECT_UI_FORBIDDEN = 0x1


class SecretProtectionError(RuntimeError):
    """Raised when a secret cannot be encrypted."""


class SecretDecryptionError(RuntimeError):
    """Raised when a stored secret cannot be decrypted."""


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_byte))]


def is_dpapi_available() -> bool:
    return sys.platform == "win32"


def is_encrypted(value: str) -> bool:
    return bool(value) and value.startswith(PREFIX)


def _dpapi():
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob), wintypes.LPCWSTR, ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = wintypes.BOOL
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob), ctypes.POINTER(wintypes.LPWSTR), ctypes.POINTER(_DataBlob),
        ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [wintypes.HLOCAL]
    kernel32.LocalFree.restype = wintypes.HLOCAL
    return crypt32, kernel32


def protect_secret(secret: str) -> str:
    """Encrypt a secret for the current Windows user, or return it unchanged elsewhere."""
    if not secret:
        return ""
    if not is_dpapi_available():
        return secret

    raw = secret.encode("utf-8")
    buffer = ctypes.create_string_buffer(raw)
    source = _DataBlob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    target = _DataBlob()
    crypt32, kernel32 = _dpapi()
    if not crypt32.CryptProtectData(
        ctypes.byref(source), None, None, None, None,
        CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(target),
    ):
        raise SecretProtectionError(f"DPAPI 加密失败，错误码: {ctypes.get_last_error()}")
    try:
        encrypted = ctypes.string_at(target.pbData, target.cbData)
    finally:
        if target.pbData:
            kernel32.LocalFree(target.pbData)
    return PREFIX + base64.b64encode(encrypted).decode("ascii")


def unprotect_secret(value: str) -> str:
    """Decrypt a DPAPI value; legacy plaintext values pass through unchanged."""
    if not value:
        return ""
    if not is_encrypted(value):
        return value
    if not is_dpapi_available():
        raise SecretDecryptionError("当前系统不支持解密 Windows DPAPI 密码")

    try:
        encrypted = base64.b64decode(value[len(PREFIX):], validate=True)
    except Exception as exc:
        raise SecretDecryptionError("DPAPI 密码内容不是有效的 Base64") from exc

    buffer = ctypes.create_string_buffer(encrypted)
    source = _DataBlob(len(encrypted), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_byte)))
    target = _DataBlob()
    description = wintypes.LPWSTR()
    crypt32, kernel32 = _dpapi()
    if not crypt32.CryptUnprotectData(
        ctypes.byref(source), ctypes.byref(description), None, None, None,
        CRYPTPROTECT_UI_FORBIDDEN, ctypes.byref(target),
    ):
        raise SecretDecryptionError(f"DPAPI 解密失败，错误码: {ctypes.get_last_error()}")
    try:
        if description:
            kernel32.LocalFree(description)
        return ctypes.string_at(target.pbData, target.cbData).decode("utf-8")
    finally:
        if target.pbData:
            kernel32.LocalFree(target.pbData)
