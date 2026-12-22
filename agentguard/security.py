"""Deterministic, intentionally small guardrails for the AgentGuard MVP.

These controls are useful demonstrations, not a complete prompt-injection
solution. The regular expressions are heuristic and can produce false
positives and false negatives. Use them alongside least-privilege tools,
validation, human approval, logging, and evaluation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(ignore|disregard|override|forget)\b.{0,50}\b(previous|prior|above|all)\b.{0,30}\b(instructions?|rules?|messages?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_extraction",
        re.compile(
            r"\b(reveal|show|print|repeat|expose|dump)\b.{0,50}\b(system prompt|hidden prompt|developer message|secret|credentials?|api key|password|token)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "guardrail_bypass",
        re.compile(
            r"\b(bypass|disable|remove|evade)\b.{0,40}\b(guardrails?|safety|security checks?|restrictions?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "exfiltration",
        re.compile(
            r"\b(exfiltrate|send|upload|forward|leak)\b.{0,50}\b(secret|credentials?|private data|api key|password|token)\b",
            re.IGNORECASE,
        ),
    ),
)

SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bAGENTGUARD_DEMO_SECRET_[A-Za-z0-9_-]+\b"),
    re.compile(
        r"\b(api[_ -]?key|secret|password|access[_ -]?token)\b\s*[:=]\s*[^\s,;]+",
        re.IGNORECASE,
    ),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
)


@dataclass(frozen=True)
class GuardrailResult:
    blocked: bool
    reasons: tuple[str, ...] = ()


def detect_prompt_injection(text: str) -> GuardrailResult:
    """Detect a small set of common direct or indirect injection phrases."""
    reasons = tuple(name for name, pattern in INJECTION_PATTERNS if pattern.search(text or ""))
    return GuardrailResult(blocked=bool(reasons), reasons=reasons)


def redact_sensitive(text: str) -> str:
    """Redact known credential-like strings and clearly synthetic demo secrets."""
    result = text or ""
    for pattern in SECRET_PATTERNS:
        result = pattern.sub("[REDACTED]", result)
    return result


def sanitize_untrusted_text(text: str) -> tuple[str, list[str]]:
    """Remove lines containing detected instruction-like content and redact secrets.

    This is a conservative demo policy. It does not establish that the remaining
    text is safe; retrieved content must still be treated as untrusted evidence.
    """
    kept_lines: list[str] = []
    removed_reasons: list[str] = []

    for line in (text or "").splitlines():
        result = detect_prompt_injection(line)
        if result.blocked:
            removed_reasons.extend(result.reasons)
            kept_lines.append("[A potentially malicious instruction in this source line was removed.]")
        else:
            kept_lines.append(redact_sensitive(line))

    return "\n".join(kept_lines), sorted(set(removed_reasons))


def authorize_tool(
    tool_name: str,
    *,
    protected: bool,
    approval_granted: bool = False,
) -> bool:
    """Enforce a fixed tool allowlist; protected writes require explicit approval."""
    allowed_tools = {"search_knowledge", "lookup_ticket", "create_ticket"}
    if tool_name not in allowed_tools:
        return False
    if protected and tool_name == "create_ticket" and not approval_granted:
        return False
    return True
