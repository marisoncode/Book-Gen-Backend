from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Set

from app.services.ai.manager import ai_service

HARD_JARGON = {
    "methodology",
    "pedagogical",
    "epistemological",
    "implementation",
    "curriculum",
    "prerequisite",
    "infrastructure",
    "characteristic",
    "characteristics",
    "simultaneously",
    "approximately",
}


def _parse_grade_number(grade: str, age_group: str) -> int:
    for src in (grade or "", age_group or ""):
        m = re.search(r"(\d+)", src)
        if m:
            num = int(m.group(1))
            if "age" in src.lower() or "year" in src.lower() or not grade:
                return max(1, num - 5)
            return max(1, num)
    return 4


def _grade_sentence_limits(grade: str, age_group: str) -> Dict[str, int]:
    g = _parse_grade_number(grade, age_group)
    if g <= 2:
        return {"max_avg": 10, "max_single": 14, "max_word_len": 10}
    if g <= 5:
        return {"max_avg": 14, "max_single": 20, "max_word_len": 12}
    return {"max_avg": 18, "max_single": 26, "max_word_len": 14}


def check_grade_level(
    text: str,
    grade: str = "",
    age_group: str = "",
    allowed_vocab: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """Checks sentence length and out-of-grade vocabulary for the target grade."""
    limits = _grade_sentence_limits(grade, age_group)
    allowed: Set[str] = {w.strip().lower() for w in (allowed_vocab or []) if w}
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if s.strip()]
    if not sentences:
        return {"ok": True, "avg_sentence_words": 0.0, "long_sentences": [], "complex_words": []}

    word_counts = [len(s.split()) for s in sentences]
    avg_words = sum(word_counts) / max(1, len(word_counts))
    long_sentences = [s for s, wc in zip(sentences, word_counts) if wc > limits["max_single"]]

    words = re.findall(r"[A-Za-z]+", text or "")
    complex_words: List[str] = []
    for w in words:
        wl = w.lower()
        if wl in allowed:
            continue
        if wl in HARD_JARGON or len(w) > limits["max_word_len"]:
            if wl not in complex_words:
                complex_words.append(wl)

    ok = (avg_words <= limits["max_avg"]) and not long_sentences and not complex_words
    return {
        "ok": ok,
        "avg_sentence_words": round(avg_words, 1),
        "long_sentences": long_sentences,
        "complex_words": complex_words,
    }


def _deterministic_split_long_sentences(text: str, max_words: int) -> str:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", (text or "").strip()) if s.strip()]
    out: List[str] = []
    for s in sentences:
        words = s.split()
        if len(words) <= max_words:
            out.append(s)
            continue
        # Split near midpoint at a comma or conjunction if possible
        mid = len(words) // 2
        split_idx = mid
        for idx in range(max(4, mid - 4), min(len(words) - 3, mid + 4)):
            if words[idx].lower() in ("and", "but", "because", "so", "while") or words[idx].endswith(","):
                split_idx = idx + (1 if words[idx].endswith(",") else 0)
                break
        part1 = " ".join(words[:split_idx]).rstrip(" ,;") + "."
        part2_words = words[split_idx:]
        if part2_words and part2_words[0].lower() in ("and", "but", "so"):
            part2_words = part2_words[1:]
        part2 = " ".join(part2_words).strip()
        if part2:
            part2 = part2[0].upper() + part2[1:]
            if not part2.endswith((".", "!", "?")):
                part2 += "."
            out.extend([part1, part2])
        else:
            out.append(part1)
    return " ".join(out)


async def rewrite_for_grade_level(
    text: str,
    grade: str = "",
    age_group: str = "",
    book_id: Optional[str] = None,
    preferred_provider: str = "auto",
    allowed_vocab: Optional[Iterable[str]] = None,
) -> str:
    """Rewrites text that exceeds grade sentence-length or vocabulary limits."""
    check = check_grade_level(text, grade=grade, age_group=age_group, allowed_vocab=allowed_vocab)
    if check["ok"]:
        return text

    limits = _grade_sentence_limits(grade, age_group)
    prompt = (
        f"Rewrite this educational paragraph for {grade or age_group} students.\n"
        f"- Keep each sentence <= {limits['max_single']} words.\n"
        f"- Replace complex words ({', '.join(check['complex_words'][:6])}) with simple kid-friendly words.\n"
        f"- Preserve all facts.\n\nText:\n{text}\n\n"
        'Return JSON: {"rewritten": "..."}'
    )
    ai_json, _ = await ai_service.generate_json_with_fallback(
        prompt,
        system_prompt="You are a children's book copy-editor. Return valid JSON.",
        preferred=preferred_provider,
        book_id=book_id,
    )
    if isinstance(ai_json, dict) and isinstance(ai_json.get("rewritten"), str) and ai_json["rewritten"].strip():
        return ai_json["rewritten"].strip()

    return _deterministic_split_long_sentences(text, limits["max_single"])
