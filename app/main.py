import logging

from fastapi import FastAPI, HTTPException
from app.schemas import TripPreferences, PlanSelection, PlanProposal, Itinerary
from app.config import settings
from app.runtime_orchestrator import RoutedOrchestrator
from app.security import SecurityCheckResult, evaluate_security_checkpoint

app = FastAPI(title="TripAdvisorAgent API")
orchestrator = RoutedOrchestrator(settings=settings)
logger = logging.getLogger("trip_advisor.security")

# Simple in-memory stores for prototype
_prefs_store = {}
_plans_store = {}
_itineraries = {}
_hotels_store = {}
_next_user_id = 1


@app.get("/health")
def health():
    return {"status": "ok", "workflow_mode": settings.workflow_mode}


@app.get("/questionnaire/start")
def start_questionnaire():
    return {"questions": [
        {"id": "destination", "text": "What's your desired destination?"},
        {"id": "dates", "text": "What are your travel dates?"},
    ]}


@app.post("/questionnaire/submit")
def submit_questionnaire(prefs: TripPreferences):
    """Run security checks, normalize preferences, and generate plan proposals."""
    global _next_user_id

    security_check: SecurityCheckResult = evaluate_security_checkpoint(prefs)
    if security_check.requires_manual_review:
        logger.warning(
            "security_event_blocked",
            extra={
                "security_event": {
                    "severity": security_check.severity,
                    "matched_markers": security_check.matched_markers,
                    "redactions_applied": security_check.redactions_applied,
                    "redacted_categories": security_check.redacted_categories,
                    "sanitized_preferences": (
                        security_check.sanitized_prefs.model_dump()
                        if security_check.sanitized_prefs
                        else None
                    ),
                }
            },
        )
        return {
            "message": "request requires manual review",
            "status": "manual_review",
            "reason": security_check.reason,
            "security": {
                "status": "security_event",
                "requires_manual_review": True,
                "severity": security_check.severity,
                "matched_markers": security_check.matched_markers,
                "redactions_applied": security_check.redactions_applied,
                "redacted_categories": security_check.redacted_categories,
                "sanitized_preferences": security_check.sanitized_prefs,
            },
        }

    sanitized_prefs = (security_check.sanitized_prefs or prefs).model_copy(update={"budget": None})

    user_id = _next_user_id
    _next_user_id += 1

    normalized_prefs, plan_bundle, runtime_metadata = orchestrator.build_plan_bundle(sanitized_prefs)
    _prefs_store[user_id] = normalized_prefs
    _plans_store[user_id] = plan_bundle.plans

    return {
        "message": "preferences received",
        "user_id": user_id,
        "security": {
            "status": "passed",
            "requires_manual_review": False,
            "severity": security_check.severity,
            "matched_markers": security_check.matched_markers,
            "redactions_applied": security_check.redactions_applied,
            "redacted_categories": security_check.redacted_categories,
        },
        "destination_recommendation": plan_bundle.destination_recommendation,
        "style_options": plan_bundle.style_options,
        "plans": plan_bundle.plans,
        "orchestration": {
            "mode_requested": runtime_metadata.mode_requested,
            "mode_used": runtime_metadata.mode_used,
            "mcp_used": runtime_metadata.mcp_used,
            "mcp_source": runtime_metadata.mcp_source,
            "stage_trace": runtime_metadata.stage_trace,
            "concept_evidence": runtime_metadata.concept_evidence,
            "fallback_reason": runtime_metadata.fallback_reason,
        },
    }


@app.get("/plans/{user_id}")
def get_plans(user_id: int):
    plans = _plans_store.get(user_id)
    if plans is None:
        raise HTTPException(status_code=404, detail="No plans found for user")
    return {"plans": plans}


@app.post("/plans/{user_id}/select")
def select_plan(user_id: int, selection: PlanSelection):
    plans = _plans_store.get(user_id)
    prefs = _prefs_store.get(user_id)
    if not plans:
        raise HTTPException(status_code=404, detail="No plans found for user")
    if not prefs:
        raise HTTPException(status_code=404, detail="No preferences found for user")

    selected = next((p for p in plans if p.id == selection.plan_id), None)
    if not selected:
        raise HTTPException(status_code=404, detail="Selected plan not found")

    selection_bundle, runtime_metadata = orchestrator.build_selection_bundle(selected, prefs)
    itinerary = selection_bundle.itinerary
    hotels = selection_bundle.hotels

    _itineraries[user_id] = {"plan": selected, "itinerary": itinerary}
    _hotels_store[user_id] = hotels

    return {
        "selected": selected,
        "hotels": hotels,
        "itinerary": itinerary,
        "orchestration": {
            "mode_requested": runtime_metadata.mode_requested,
            "mode_used": runtime_metadata.mode_used,
            "mcp_used": runtime_metadata.mcp_used,
            "mcp_source": runtime_metadata.mcp_source,
            "stage_trace": runtime_metadata.stage_trace,
            "concept_evidence": runtime_metadata.concept_evidence,
            "fallback_reason": runtime_metadata.fallback_reason,
        },
    }


@app.get("/itinerary/{user_id}")
def get_itinerary(user_id: int):
    entry = _itineraries.get(user_id)
    if not entry:
        raise HTTPException(status_code=404, detail="No itinerary found for user")
    return entry


@app.get("/hotels/{user_id}")
def get_hotels(user_id: int):
    hotels = _hotels_store.get(user_id)
    if not hotels:
        raise HTTPException(status_code=404, detail="No hotel recommendations found for user")
    return {"hotels": hotels}

