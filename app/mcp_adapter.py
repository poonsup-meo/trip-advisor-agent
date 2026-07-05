import json
from dataclasses import dataclass
from urllib import error, request

from app.config import Settings
from app.schemas import TripPreferences


@dataclass
class MCPContextResult:
    used: bool
    source: str
    context: str
    error: str | None = None


class MCPTravelContextClient:
    """Fetches optional travel context from an MCP server with safe fallback."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def get_destination_context(self, prefs: TripPreferences) -> MCPContextResult:
        destination = prefs.destination
        if not destination:
            return MCPContextResult(
                used=False,
                source="local_fallback",
                context="No destination context available yet.",
            )

        if not self.settings.mcp_enabled or not self.settings.mcp_server_url:
            return MCPContextResult(
                used=False,
                source="local_fallback",
                context=(
                    f"Season-aware planning note for {destination}: include weather checks and "
                    "avoid overpacked same-day transit legs."
                ),
            )

        payload = {
            "jsonrpc": "2.0",
            "id": "trip-context",
            "method": "tools/call",
            "params": {
                "name": "travel_context",
                "arguments": {
                    "destination": destination,
                    "start_date": prefs.start_date,
                    "end_date": prefs.end_date,
                    "travelers": prefs.travelers,
                    "trip_type": prefs.trip_type,
                    "travel_style": prefs.travel_style,
                },
            },
        }

        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            self.settings.mcp_server_url,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )

        try:
            with request.urlopen(req, timeout=self.settings.mcp_timeout_seconds) as response:
                response_body = response.read().decode("utf-8")
        except error.URLError as exc:
            return MCPContextResult(
                used=False,
                source="local_fallback",
                context=(
                    f"Fallback context for {destination}: prioritize realistic pacing and seasonal fit."
                ),
                error=str(exc),
            )

        try:
            parsed = json.loads(response_body)
        except json.JSONDecodeError as exc:
            return MCPContextResult(
                used=False,
                source="local_fallback",
                context=f"Fallback context for {destination}: include weather and local transit checks.",
                error=f"Invalid MCP JSON response: {exc}",
            )

        text = self._extract_text(parsed)
        if not text:
            return MCPContextResult(
                used=False,
                source="local_fallback",
                context=f"Fallback context for {destination}: recommend balanced itinerary pacing.",
                error="MCP response had no usable text context",
            )

        return MCPContextResult(
            used=True,
            source="mcp_server",
            context=text,
        )

    @staticmethod
    def _extract_text(payload: dict) -> str:
        result = payload.get("result") if isinstance(payload, dict) else None
        if not isinstance(result, dict):
            return ""

        if isinstance(result.get("context"), str):
            return result["context"].strip()

        content = result.get("content")
        if not isinstance(content, list):
            return ""

        chunks: list[str] = []
        for entry in content:
            if not isinstance(entry, dict):
                continue
            text = entry.get("text")
            if isinstance(text, str) and text.strip():
                chunks.append(text.strip())

        return " ".join(chunks).strip()
