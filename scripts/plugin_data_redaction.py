#!/usr/bin/env python3
"""Agent-safe redaction helpers for Obsidian plugin data.json files.

Shared by verify_task_plugins.py and verify_vault_integrations.py so neither
script returns or prints raw credential values. Redaction semantics mirror
obsidian-update-guard's guard.py: secret-named keys become ``<REDACTED>``,
structural field descriptors and hotkey bindings keep their ``key`` values,
and inline tokens/assignments/credential URLs are scrubbed from strings.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

REDACTED = "<REDACTED>"
_SECRET_KEY_MARKERS = (
    "token", "secret", "password", "passwd", "credential", "apikey",
    "authorization", "bearer", "cookie", "privatekey", "licensekey",
    "clientsecret", "accesskey", "sessionid", "refreshtoken",
)
_INLINE_KEY_RE = (
    r"(?:api[_-]?key|access[_-]?token|refresh[_-]?token|token|secret|"
    r"password|passwd|pwd|authorization)"
)
_INLINE_QUOTED_RE = r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''
_INLINE_UNQUOTED_RE = r"[^\s'\"&,;<>]+"
_INLINE_BEARER_RE = re.compile(
    r"(?i)\bBearer\s+"
    r'(?:"((?:\\.|[^"\\])*)"|\'((?:\\.|[^\'\\])*)\'|([^\s\'"&,;<>]+))'
)
_INLINE_ASSIGN_CAPTURE_RE = re.compile(
    r"(?i)\b[\"']?" + _INLINE_KEY_RE + r"[\"']?\s*[:=]\s*"
    r"(?:(?:bearer|basic|token)\s+)?"
    r'(?:"((?:\\.|[^"\\])*)"|\'((?:\\.|[^\'\\])*)\'|([^\s\'"&,;<>]+))'
)
_INLINE_CREDENTIAL_RE = re.compile(
    r"(?i)\b([a-z][a-z0-9+.-]*://)([^\s/:@'\"]+):"
    r"([^\s/?#@'\"]*(?:@[^\s/?#@'\"]*)*)@"
)
_INLINE_ASSIGN_PATTERN = (
    r"(?P<assign_prefix>\b[\"']?" + _INLINE_KEY_RE + r"[\"']?\s*[:=]\s*)"
    r"(?:(?:bearer|basic|token)\s+)?"
    r"(?:" + _INLINE_QUOTED_RE + r"|" + _INLINE_UNQUOTED_RE + r")"
)
_INLINE_BEARER_PATTERN = (
    r"(?P<bearer_prefix>\bBearer\s+)"
    r"(?:" + _INLINE_QUOTED_RE + r"|" + _INLINE_UNQUOTED_RE + r")"
)
_INLINE_URL_PATTERN = (
    r"(?P<url_prefix>\b[a-z][a-z0-9+.-]*://)"
    r"(?P<url_userinfo>[^\s'\"<>/?#]+)@"
)
_INLINE_REDACT_RE = re.compile(
    r"(?:" + _INLINE_ASSIGN_PATTERN + r"|" + _INLINE_BEARER_PATTERN
    + r"|" + _INLINE_URL_PATTERN + r")",
    re.IGNORECASE,
)


class PluginDataError(ValueError):
    """Content-free error for unreadable or invalid plugin data.json files."""


def _key_tokens(key: str) -> list[str]:
    s = str(key)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
    return [part.lower() for part in s.split("_") if part]


def is_secret_key(key: str, parent=None, path: str = "", source_file: str = "") -> bool:
    raw = str(key)
    k = raw.lower().replace(" ", "")
    if k.endswith("_redacted") or k.endswith("-redacted") or k == "redacted":
        return False
    tokens = _key_tokens(raw)
    if not tokens:
        return False
    if tokens == ["key"]:
        # Structural field descriptors and hotkey bindings keep their "key".
        if isinstance(parent, dict):
            if "modifiers" in parent:
                return False
            if "type" in parent and any(
                marker in path for marker in ("userFields", "modalFields", ".fields[")
            ):
                return False
        if source_file == "hotkeys.json" and path:
            return False
        return True
    if tokens == ["refresh"]:
        return True
    if "pat" in tokens or "pwd" in tokens:
        return True
    for token in tokens:
        if token in ("auth", "oauth") or (
            token.startswith("auth") and not token.startswith("author")
        ):
            return True
    compact = "".join(tokens)
    return any(marker in compact for marker in _SECRET_KEY_MARKERS)


def _first_captured(match) -> str | None:
    for value in match.groups():
        if value is not None:
            return value
    return None


def _extract_inline_secrets(text: str) -> list[str]:
    if not isinstance(text, str) or not text:
        return []
    found: list[str] = []
    for m in _INLINE_BEARER_RE.finditer(text):
        value = _first_captured(m)
        if value is not None:
            found.append(value)
    for m in _INLINE_ASSIGN_CAPTURE_RE.finditer(text):
        value = _first_captured(m)
        if value is not None:
            found.append(value)
    for m in _INLINE_CREDENTIAL_RE.finditer(text):
        pwd = m.group(3)
        if pwd:
            found.append(pwd)
    return [
        item.strip()
        for item in found
        if isinstance(item, str)
        and item.strip()
        and len(item.strip()) >= 3
        and item.strip() != REDACTED
        and REDACTED not in item
    ]


def _register_secret(value, secrets: set[str]) -> None:
    if isinstance(value, str):
        v = value.strip()
        if v and len(v) >= 3 and v != REDACTED:
            secrets.add(v)
    elif isinstance(value, dict):
        for v in value.values():
            _register_secret(v, secrets)
    elif isinstance(value, list):
        for v in value:
            _register_secret(v, secrets)


def _collect_json_secrets(obj, secrets: set[str], path: str = "", source_file: str = "") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            if is_secret_key(str(k), parent=obj, path=path, source_file=source_file):
                _register_secret(v, secrets)
            else:
                _collect_json_secrets(v, secrets, p, source_file)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _collect_json_secrets(v, secrets, f"{path}[{i}]", source_file)
    elif isinstance(obj, str):
        for secret in _extract_inline_secrets(obj):
            if len(secret) >= 3:
                secrets.add(secret)


def _redact_inline_match(match) -> str:
    url_prefix = match.group("url_prefix")
    if url_prefix is not None:
        return url_prefix + REDACTED + "@"
    prefix = match.group("assign_prefix")
    if prefix is None:
        prefix = match.group("bearer_prefix")
    return (prefix or "") + REDACTED


def redact_text(text, secrets: set[str] | None = None) -> str:
    s = str(text)
    # Single leftmost-wins pass: outer assignments/Bearer values beat embedded
    # URL userinfo, while URL userinfo beats assignment-like text inside it.
    s = _INLINE_REDACT_RE.sub(_redact_inline_match, s)
    for secret in sorted(secrets or (), key=len, reverse=True):
        if secret:
            s = s.replace(secret, REDACTED)
    return s


def _redact_value(obj, secrets: set[str], path: str = "", source_file: str = ""):
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            p = f"{path}.{k}" if path else str(k)
            if is_secret_key(str(k), parent=obj, path=path, source_file=source_file):
                out[k] = REDACTED
            else:
                out[k] = _redact_value(v, secrets, p, source_file)
        return out
    if isinstance(obj, list):
        return [
            _redact_value(v, secrets, f"{path}[{i}]", source_file)
            for i, v in enumerate(obj)
        ]
    if isinstance(obj, str):
        return redact_text(obj, secrets)
    return obj


def redact_json(obj, source_file: str = ""):
    """Return a key-preserving deep copy with secret values replaced."""
    secrets: set[str] = set()
    _collect_json_secrets(obj, secrets, source_file=source_file)
    return _redact_value(obj, secrets, "", source_file)


def load_plugin_data(path: Path):
    """Read a plugin data.json and return only its redacted copy.

    Raises PluginDataError with a content-free reason for unreadable files,
    invalid UTF-8, malformed JSON, or non-object JSON payloads.
    """
    path = Path(path)
    try:
        raw_bytes = path.read_bytes()
    except OSError:
        raise PluginDataError("plugin data.json could not be read") from None
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise PluginDataError("plugin data.json is not valid UTF-8") from None
    try:
        raw = json.loads(text)
    except json.JSONDecodeError:
        raise PluginDataError("plugin data.json is not valid JSON") from None
    if not isinstance(raw, dict):
        raise PluginDataError("plugin data.json must be a JSON object")
    return redact_json(raw, source_file=path.name.lower())
