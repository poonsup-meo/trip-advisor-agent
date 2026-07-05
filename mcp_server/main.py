from datetime import UTC, datetime
import json
from urllib import error, parse, request

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel


class JSONRPCRequest(BaseModel):
    jsonrpc: str
    id: str | int | None = None
    method: str
    params: dict | None = None


app = FastAPI(title="TripAdvisorAgent MCP Server")
_MEMORY_STORE: dict[str, dict[str, str]] = {}


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "travel-context-mcp",
        "providers": ["time", "fetch", "memory"],
    }


@app.post("/mcp")
def handle_mcp(payload: JSONRPCRequest) -> dict:
    if payload.method != "tools/call":
        raise HTTPException(status_code=400, detail="Unsupported method")

    params = payload.params or {}
    tool_name = params.get("name")
    arguments = params.get("arguments") or {}

    if tool_name != "travel_context":
        raise HTTPException(status_code=400, detail="Unsupported tool")

    destination = str(arguments.get("destination") or "unknown destination")
    start_date = str(arguments.get("start_date") or "")
    end_date = str(arguments.get("end_date") or "")
    travelers = arguments.get("travelers")
    trip_type = str(arguments.get("trip_type") or "")
    travel_style = str(arguments.get("travel_style") or "")

    memory_key = str(arguments.get("memory_key") or "default")

    season_hint = _season_hint_for_dates(start_date, end_date)
    traveler_hint = _traveler_hint(travelers, trip_type)
    style_hint = _style_hint(travel_style)

    time_note = _time_provider_note(start_date, end_date)
    fetch_note = _fetch_provider_note(destination)
    memory_note = _memory_provider_note(memory_key, destination, trip_type, travel_style)

    context = (
        f"Travel context for {destination}. "
        f"{season_hint} "
        f"{traveler_hint} "
        f"{style_hint} "
        f"{time_note} "
        f"{fetch_note} "
        f"{memory_note} "
        "Keep daily transit realistic and include weather-aware packing advice."
    ).strip()

    source_details = {
        "time": "local_gateway",
        "fetch": "wikipedia_summary_or_fallback",
        "memory": "in_process_memory",
    }

    return {
        "jsonrpc": "2.0",
        "id": payload.id,
        "result": {
            "context": context,
            "content": [{"type": "text", "text": context}],
            "source_details": source_details,
        },
    }


def _season_hint_for_dates(start_date: str, end_date: str) -> str:
    if start_date or end_date:
        return "Check destination seasonality and local event calendar for selected dates."
    return "Dates are flexible, so present options with clear seasonal trade-offs."


def _traveler_hint(travelers: int | None, trip_type: str) -> str:
    if travelers and travelers >= 5:
        return "Group size is larger, so prioritize efficient transfers and reservation-friendly venues."
    if "family" in trip_type.lower():
        return "Family profile detected, so include child-friendly pacing and short transfer legs."
    return "Traveler profile is general, so provide balanced pace options."


def _style_hint(travel_style: str) -> str:
    style = travel_style.lower()
    if "adventure" in style:
        return "Adventure style requested, so include active blocks with recovery windows."
    if "relax" in style:
        return "Relaxed style requested, so avoid overpacked activity sequencing."
    return "Use mixed itinerary intensity to support broad preferences."


def _time_provider_note(start_date: str, end_date: str) -> str:
    now_utc = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    if start_date and end_date:
        return (
            f"Time provider note: current baseline is {now_utc}; "
            f"trip window is {start_date} to {end_date}."
        )
    return f"Time provider note: current baseline is {now_utc}."


def _fetch_provider_note(destination: str) -> str:
    summary = _fetch_wikipedia_summary(destination)
    if summary:
        return f"Fetch provider note: {summary}"
    return (
        "Fetch provider note: use official tourism and transport pages for live advisories "
        "when web summaries are unavailable."
    )


def _fetch_wikipedia_summary(destination: str) -> str:
    title = parse.quote(destination.strip().replace(" ", "_"))
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{title}"
    req = request.Request(url, headers={"Accept": "application/json"})
    try:
        with request.urlopen(req, timeout=2.5) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (error.URLError, json.JSONDecodeError, TimeoutError):
        return ""

    extract = payload.get("extract")
    if not isinstance(extract, str) or not extract.strip():
        return ""
    # Keep context compact to avoid overloading downstream prompts.
    trimmed = extract.strip().replace("\n", " ")
    return trimmed[:220]


def _memory_provider_note(
    memory_key: str,
    destination: str,
    trip_type: str,
    travel_style: str,
) -> str:
    key = memory_key.strip() or "default"
    memory = _MEMORY_STORE.get(key)
    if memory:
        previous_destination = memory.get("destination") or "unknown"
        previous_trip_type = memory.get("trip_type") or "general"
        previous_style = memory.get("travel_style") or "balanced"
        note = (
            f"Memory provider note: previous trip was {previous_destination} "
            f"({previous_trip_type}, {previous_style})."
        )
    else:
        note = "Memory provider note: no prior profile found for this key."

    _MEMORY_STORE[key] = {
        "destination": destination,
        "trip_type": trip_type,
        "travel_style": travel_style,
    }
    return note
