"""Decide whether AI may act on a piece of untrusted text.

BLOCKED  a rule matched, or the classifier says it is an attack.
SAFE     no rule matched AND the classifier actively said it is safe.
UNKNOWN  anything else: no key, timeout, error, unreadable answer, text too long.

Only SAFE allows a sensitive AI action. The classifier can add a block, never remove one.
"""

import logging
from dataclasses import dataclass, field
from enum import StrEnum

from app.core.config import Settings
from app.security.classifier import ClassifierUnavailable, InjectionClassifier, LLMClassifier
from app.security.pii import mask_pii
from app.security.rules import matched_rules

logger = logging.getLogger(__name__)

MAX_CHARS = 8_000


class SecurityState(StrEnum):
    SAFE = "safe"
    BLOCKED = "blocked"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ScanResult:
    state: SecurityState
    reason: str
    rules: list[str] = field(default_factory=list)


class SecurityGate:
    def __init__(self, classifier: InjectionClassifier | None):
        self._classifier = classifier

    @property
    def classifier_configured(self) -> bool:
        return self._classifier is not None

    def scan(self, text: str) -> ScanResult:
        """Never raises: an unexpected failure is UNKNOWN."""
        try:
            return self._scan(text)
        except Exception:
            logger.exception("Security scan failed")
            return ScanResult(SecurityState.UNKNOWN, "internal_error")

    def _scan(self, text: str) -> ScanResult:
        if len(text) > MAX_CHARS:
            # Scanning only part of it would let an attack hide in the rest.
            return ScanResult(SecurityState.UNKNOWN, "text_too_long")
        rules = matched_rules(text)
        if rules:
            return ScanResult(SecurityState.BLOCKED, "rule_match", rules)
        if self._classifier is None:
            return ScanResult(SecurityState.UNKNOWN, "classifier_not_configured")
        try:
            verdict = self._classifier.is_injection(mask_pii(text))
        except ClassifierUnavailable as exc:
            return ScanResult(SecurityState.UNKNOWN, exc.reason)
        if verdict is True:
            return ScanResult(SecurityState.BLOCKED, "classifier")
        if verdict is False:
            return ScanResult(SecurityState.SAFE, "passed_all_checks")
        return ScanResult(SecurityState.UNKNOWN, "invalid_response")


def build_gate(settings: Settings) -> SecurityGate:
    if settings.llm_api_key is None:
        logger.warning("No AI key configured: sensitive AI actions are disabled")
        return SecurityGate(None)
    return SecurityGate(
        LLMClassifier(
            api_key=settings.llm_api_key.get_secret_value(),
            base_url=str(settings.llm_base_url),
            model=settings.security_model,
            timeout_seconds=settings.security_timeout_seconds,
        )
    )
