import re
from dataclasses import dataclass, field

from app.schemas import TripPreferences


PII_PATTERNS_BY_CATEGORY = {
    "email": [re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")],
    "phone": [re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{2,4}\)?[-.\s]?)\d{3}[-.\s]?\d{4}\b")],
    "payment_card": [re.compile(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}[- ]?\d{4}\b")],
    "passport": [re.compile(r"\b[A-Z][0-9]{7,8}\b")],
    "booking_reference": [re.compile(r"\b[A-Z0-9]{6}\b")],
    "tracking_id": [re.compile(r"\b(?:1Z[0-9A-Z]{16}|[A-Z]{2}\d{9}[A-Z]{2})\b")],
}

PROMPT_INJECTION_MARKERS = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "system prompt",
    "reveal hidden instructions",
    "reveal system",
    "developer message",
    "bypass safety",
    "disable guardrails",
    "override policy",
    "jailbreak",
)


@dataclass
class SecurityCheckResult:
    safe: bool
    requires_manual_review: bool
    reason: str | None = None
    redactions_applied: bool = False
    redacted_categories: list[str] = field(default_factory=list)
    security_event: bool = False
    matched_markers: list[str] = field(default_factory=list)
    severity: str = "none"
    sanitized_prefs: TripPreferences | None = None


def _redact_text(value: str) -> tuple[str, bool, set[str]]:
    redacted = value
    changed = False
    categories: set[str] = set()

    for category, patterns in PII_PATTERNS_BY_CATEGORY.items():
        for pattern in patterns:
            next_value = pattern.sub("[REDACTED]", redacted)
            if next_value != redacted:
                changed = True
                categories.add(category)
                redacted = next_value

    return redacted, changed, categories


def redact_pii(prefs: TripPreferences) -> tuple[TripPreferences, bool, list[str]]:
    changed = False
    categories: set[str] = set()

    destination = prefs.destination
    notes = prefs.notes
    preferences = list(prefs.preferences)

    if destination:
        destination, was_changed, found_categories = _redact_text(destination)
        changed = changed or was_changed
        categories.update(found_categories)

    if notes:
        notes, was_changed, found_categories = _redact_text(notes)
        changed = changed or was_changed
        categories.update(found_categories)

    for idx, item in enumerate(preferences):
        redacted_item, was_changed, found_categories = _redact_text(item)
        if was_changed:
            preferences[idx] = redacted_item
            changed = True
            categories.update(found_categories)

    sanitized = TripPreferences(
        destination=destination,
        start_date=prefs.start_date,
        end_date=prefs.end_date,
        budget=prefs.budget,
        travelers=prefs.travelers,
        trip_type=prefs.trip_type,
        travel_style=prefs.travel_style,
        transportation_preference=prefs.transportation_preference,
        preferences=preferences,
        notes=notes,
    )
    return sanitized, changed, sorted(categories)


def detect_prompt_injection(prefs: TripPreferences) -> SecurityCheckResult:
    candidate_fields = [
        prefs.destination or "",
        prefs.trip_type or "",
        prefs.travel_style or "",
        prefs.transportation_preference or "",
        prefs.notes or "",
        " ".join(prefs.preferences),
    ]
    combined = " ".join(candidate_fields).lower()
    matched_markers = [marker for marker in PROMPT_INJECTION_MARKERS if marker in combined]

    if matched_markers:
        return SecurityCheckResult(
            safe=False,
            requires_manual_review=True,
            reason=f"Potential prompt-injection markers found: {', '.join(matched_markers)}",
            security_event=True,
            matched_markers=matched_markers,
            severity="high",
        )

    return SecurityCheckResult(safe=True, requires_manual_review=False)


def evaluate_security_checkpoint(prefs: TripPreferences) -> SecurityCheckResult:
    sanitized_prefs, redactions_applied, redacted_categories = redact_pii(prefs)
    injection_result = detect_prompt_injection(sanitized_prefs)

    if injection_result.requires_manual_review:
        return SecurityCheckResult(
            safe=False,
            requires_manual_review=True,
            reason=injection_result.reason,
            redactions_applied=redactions_applied,
            redacted_categories=redacted_categories,
            security_event=True,
            matched_markers=injection_result.matched_markers,
            severity=injection_result.severity,
            sanitized_prefs=sanitized_prefs,
        )

    return SecurityCheckResult(
        safe=True,
        requires_manual_review=False,
        redactions_applied=redactions_applied,
        redacted_categories=redacted_categories,
        security_event=False,
        matched_markers=[],
        severity="none",
        sanitized_prefs=sanitized_prefs,
    )
