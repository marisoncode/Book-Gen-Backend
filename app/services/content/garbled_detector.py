"""Garbled Indic text detector for pypdf-extracted Tamil and Devanagari text.

Detects:
- Replacement characters (U+FFFD)
- Orphan vowel signs / matras at word start or after whitespace/punctuation
- Consecutive virama/halant or duplicate combining vowel signs
"""
from __future__ import annotations

import re
from typing import Dict, List

# Tamil combining vowel signs & virama (U+0BBE–U+0BCD, U+0BD7)
_TAMIL_VOWEL_SIGNS = "\u0bbe\u0bbf\u0bc0\u0bc1\u0bc2\u0bc6\u0bc7\u0bc8\u0bca\u0bcb\u0bcc\u0bcd\u0bd7"
_TAMIL_VIRAMA = "\u0bcd"

# Devanagari combining vowel signs & halant (U+093E–U+094D)
_DEVA_VOWEL_SIGNS = "\u093e\u093f\u0940\u0941\u0942\u0943\u0944\u0947\u0948\u0949\u094a\u094b\u094c\u094d"
_DEVA_VIRAMA = "\u094d"

_ALL_SIGNS = _TAMIL_VOWEL_SIGNS + _DEVA_VOWEL_SIGNS

_ORPHAN_SIGN_RE = re.compile(rf"(?:^|[\s(\[{{\"',.;:!?])([{re.escape(_ALL_SIGNS)}])")
_DUP_VIRAMA_RE = re.compile(rf"([{re.escape(_TAMIL_VIRAMA + _DEVA_VIRAMA)}]){{2,}}")
_DUP_SIGN_RE = re.compile(rf"([{re.escape(_ALL_SIGNS)}])\1+")


def detect_garbled_spans(text: str) -> List[Dict[str, str]]:
    """Return a list of suspected corrupted spans found in `text`."""
    if not text:
        return []
    findings: List[Dict[str, str]] = []

    if "\ufffd" in text:
        for m in re.finditer(r"\S*\ufffd\S*", text):
            findings.append({"span": m.group(0), "reason": "replacement_char"})

    for m in _ORPHAN_SIGN_RE.finditer(text):
        start = max(0, m.start() - 2)
        end = min(len(text), m.end() + 6)
        findings.append({"span": text[start:end].strip(), "reason": "orphan_vowel_sign"})

    for m in _DUP_VIRAMA_RE.finditer(text):
        start = max(0, m.start() - 3)
        end = min(len(text), m.end() + 3)
        findings.append({"span": text[start:end].strip(), "reason": "consecutive_virama"})

    for m in _DUP_SIGN_RE.finditer(text):
        start = max(0, m.start() - 3)
        end = min(len(text), m.end() + 3)
        findings.append({"span": text[start:end].strip(), "reason": "duplicate_vowel_sign"})

    return findings


def detect_scripts(text: str) -> List[str]:
    """Return Unicode script families present in `text`."""
    scripts: List[str] = []
    if any("a" <= ch.lower() <= "z" for ch in text):
        scripts.append("Latin")
    if any("\u0b80" <= ch <= "\u0bff" for ch in text):
        scripts.append("Tamil")
    if any("\u0900" <= ch <= "\u097f" for ch in text):
        scripts.append("Devanagari")
    return scripts or ["Latin"]
