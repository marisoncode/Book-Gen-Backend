from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional

from app.services.ai.manager import ai_service

logger = logging.getLogger(__name__)

_MATH_EXPR_RE = re.compile(r"(\d+(?:\.\d+)?)\s*([+\-×x*÷/])\s*(\d+(?:\.\d+)?)")


def solve_simple_math(question_text: str) -> Optional[float]:
    """Deterministically solves simple two-operand arithmetic found in a question."""
    m = _MATH_EXPR_RE.search(question_text or "")
    if not m:
        return None
    a = float(m.group(1))
    op = m.group(2).lower()
    b = float(m.group(3))
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op in ("×", "x", "*"):
        return a * b
    if op in ("÷", "/") and b != 0:
        return a / b
    return None


def _find_matching_option(options: List[str], val: float) -> Optional[int]:
    for idx, opt in enumerate(options):
        nums = re.findall(r"-?\d+(?:\.\d+)?", str(opt))
        if len(nums) == 1:
            try:
                if abs(float(nums[0]) - val) < 1e-6:
                    return idx
            except ValueError:
                continue
    return None


async def verify_mcq_answers(
    questions: List[Dict[str, Any]],
    book_id: Optional[str] = None,
    preferred_provider: str = "auto",
) -> List[Dict[str, Any]]:
    """
    Independent solve pass for MCQ & math questions:
    1. Deterministic arithmetic solver checks math expressions against options.
    2. For non-math questions, asks the AI to solve the question independently without
       seeing the original correct_index, and reconciles mismatches.
    """
    if not questions:
        return questions

    pending_ai: List[int] = []
    for idx, q in enumerate(questions):
        if not isinstance(q, dict):
            continue
        opts = [str(o) for o in (q.get("options") or [])]
        if not opts:
            continue
        math_val = solve_simple_math(str(q.get("question", "")))
        if math_val is not None:
            matched_idx = _find_matching_option(opts, math_val)
            if matched_idx is not None and matched_idx != q.get("correct_index"):
                logger.info(
                    "Math verifier corrected Q%d correct_index from %s to %s",
                    idx + 1,
                    q.get("correct_index"),
                    matched_idx,
                )
                q["correct_index"] = matched_idx
                q["explanation"] = f"Verified calculation result is {int(math_val) if math_val.is_integer() else round(math_val, 2)}."
        else:
            pending_ai.append(idx)

    if pending_ai:
        blind_items = [
            {
                "q_index": idx,
                "question": questions[idx].get("question", ""),
                "options": questions[idx].get("options", []),
            }
            for idx in pending_ai
        ]
        prompt = (
            "Independently solve each multiple-choice question below and pick the 0-based index "
            "of the single factually correct option.\n"
            f"Questions: {blind_items}\n\n"
            'Return JSON: {"answers": [{"q_index": int, "correct_index": int}]}'
        )
        ai_json, _ = await ai_service.generate_json_with_fallback(
            prompt,
            system_prompt="You are an independent educational fact-checker. Return valid JSON.",
            preferred=preferred_provider,
            book_id=book_id,
        )
        if isinstance(ai_json, dict) and isinstance(ai_json.get("answers"), list):
            for ans in ai_json["answers"]:
                if not isinstance(ans, dict):
                    continue
                qi = ans.get("q_index")
                ci = ans.get("correct_index")
                if isinstance(qi, int) and 0 <= qi < len(questions) and isinstance(ci, int):
                    opts = questions[qi].get("options") or []
                    if 0 <= ci < len(opts) and ci != questions[qi].get("correct_index"):
                        logger.info(
                            "Independent AI solve pass updated Q%d correct_index from %s to %s",
                            qi + 1,
                            questions[qi].get("correct_index"),
                            ci,
                        )
                        questions[qi]["correct_index"] = ci

    return questions
