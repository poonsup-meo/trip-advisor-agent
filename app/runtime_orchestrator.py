import json
import re
import subprocess
from dataclasses import dataclass
from datetime import date

from app.agent_workflow import PlanBundle, SelectionBundle, TripOrchestrator
from app.config import Settings
from app.mcp_adapter import MCPTravelContextClient
from app.schemas import (
    DestinationRecommendation,
    DailyHotelRecommendation,
    HotelRecommendation,
    Itinerary,
    ItineraryDay,
    ItineraryItem,
    PlanProposal,
    TripPreferences,
)


@dataclass
class RuntimeMetadata:
    mode_requested: str
    mode_used: str
    mcp_used: bool
    mcp_source: str
    stage_trace: list[str]
    concept_evidence: list[str]
    fallback_reason: str | None = None


class RuntimeOrchestrationError(RuntimeError):
    pass


class RoutedOrchestrator:
    """Routes workflow execution to deterministic or adk_cli runtime."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.deterministic = TripOrchestrator(max_itinerary_days=settings.max_itinerary_days)
        self.mcp_client = MCPTravelContextClient(settings)

    @staticmethod
    def _concept_evidence() -> list[str]:
        return [
            "Agent_orchestration_multi_stage",
            "Security_features_pii_and_injection_checks",
            "Deployability_env_driven_fastapi_runtime",
            "Agent_skills_agents_cli_runtime_path",
        ]

    @staticmethod
    def _with_context_note(prefs: TripPreferences, context_note: str) -> TripPreferences:
        merged_notes = (prefs.notes or "").strip()
        if merged_notes:
            merged_notes = f"{merged_notes} | Context: {context_note}"
        else:
            merged_notes = f"Context: {context_note}"

        return TripPreferences(
            destination=prefs.destination,
            start_date=prefs.start_date,
            end_date=prefs.end_date,
            budget=None,
            travelers=prefs.travelers,
            trip_type=prefs.trip_type,
            travel_style=prefs.travel_style,
            transportation_preference=prefs.transportation_preference,
            preferences=prefs.preferences,
            notes=merged_notes,
        )

    def build_plan_bundle(self, prefs: TripPreferences) -> tuple[TripPreferences, PlanBundle, RuntimeMetadata]:
        normalized = self.deterministic.intake_agent.run(prefs)
        mcp_result = self.mcp_client.get_destination_context(normalized)
        enriched = self._with_context_note(normalized, mcp_result.context)
        concept_evidence = self._concept_evidence()

        if self.settings.workflow_mode != "adk_cli":
            _, bundle = self.deterministic.build_plan_bundle(enriched)
            return enriched, bundle, RuntimeMetadata(
                mode_requested=self.settings.workflow_mode,
                mode_used="deterministic",
                mcp_used=mcp_result.used,
                mcp_source=mcp_result.source,
                stage_trace=["intake", "destination", "planner"],
                concept_evidence=concept_evidence,
            )

        try:
            bundle = self._build_plan_bundle_adk(enriched)
            return enriched, bundle, RuntimeMetadata(
                mode_requested=self.settings.workflow_mode,
                mode_used="adk_cli",
                mcp_used=mcp_result.used,
                mcp_source=mcp_result.source,
                stage_trace=["intake", "mcp_context", "destination", "planner"],
                concept_evidence=concept_evidence,
            )
        except Exception as exc:  # noqa: BLE001
            _, fallback = self.deterministic.build_plan_bundle(enriched)
            return enriched, fallback, RuntimeMetadata(
                mode_requested=self.settings.workflow_mode,
                mode_used="deterministic",
                mcp_used=mcp_result.used,
                mcp_source=mcp_result.source,
                stage_trace=["intake", "mcp_context", "destination", "planner", "fallback_deterministic"],
                concept_evidence=concept_evidence,
                fallback_reason=str(exc),
            )

    def build_selection_bundle(
        self,
        selected_plan: PlanProposal,
        prefs: TripPreferences,
    ) -> tuple[SelectionBundle, RuntimeMetadata]:
        concept_evidence = self._concept_evidence()
        if self.settings.workflow_mode != "adk_cli":
            bundle = self.deterministic.build_selection_bundle(selected_plan, prefs)
            return bundle, RuntimeMetadata(
                mode_requested=self.settings.workflow_mode,
                mode_used="deterministic",
                mcp_used=False,
                mcp_source="not_used",
                stage_trace=["hotel", "itinerary"],
                concept_evidence=concept_evidence,
            )

        try:
            bundle = self._build_selection_bundle_adk(selected_plan, prefs)
            return bundle, RuntimeMetadata(
                mode_requested=self.settings.workflow_mode,
                mode_used="adk_cli",
                mcp_used=False,
                mcp_source="not_used",
                stage_trace=["hotel", "itinerary"],
                concept_evidence=concept_evidence,
            )
        except Exception as exc:  # noqa: BLE001
            fallback = self.deterministic.build_selection_bundle(selected_plan, prefs)
            return fallback, RuntimeMetadata(
                mode_requested=self.settings.workflow_mode,
                mode_used="deterministic",
                mcp_used=False,
                mcp_source="not_used",
                stage_trace=["hotel", "itinerary", "fallback_deterministic"],
                concept_evidence=concept_evidence,
                fallback_reason=str(exc),
            )

    def _build_plan_bundle_adk(self, prefs: TripPreferences) -> PlanBundle:
        prompt = (
            "You are a travel planning agent. "
            "Return only valid JSON with keys destination_recommendation, style_options, plans. "
            "destination_recommendation must contain name and reason. "
            "style_options must contain exactly 3 short strings. "
            "plans must contain exactly 3 objects with title, summary, score (0-1 float). "
            f"User input: {prefs.model_dump_json()}"
        )

        payload = self._run_agents_cli_json(prompt)

        recommendation_data = payload.get("destination_recommendation")
        style_options = payload.get("style_options")
        plans_data = payload.get("plans")

        if not isinstance(recommendation_data, dict):
            raise RuntimeOrchestrationError("Missing or invalid destination_recommendation from adk_cli")
        if not isinstance(style_options, list) or len(style_options) < 3:
            raise RuntimeOrchestrationError("Missing or invalid style_options from adk_cli")
        if not isinstance(plans_data, list) or len(plans_data) < 3:
            raise RuntimeOrchestrationError("Missing or invalid plans from adk_cli")

        recommendation = DestinationRecommendation(
            name=str(recommendation_data.get("name") or prefs.destination or "Suggested destination"),
            reason=str(recommendation_data.get("reason") or "Generated by ADK runtime path."),
        )

        plans: list[PlanProposal] = []
        for index, entry in enumerate(plans_data[:3], start=1):
            if not isinstance(entry, dict):
                continue
            plans.append(
                PlanProposal(
                    id=index,
                    title=str(entry.get("title") or f"Plan {index}"),
                    summary=str(entry.get("summary") or "No summary provided."),
                    score=float(entry.get("score") or (0.6 + index * 0.1)),
                )
            )

        if len(plans) < 3:
            raise RuntimeOrchestrationError("ADK response did not contain 3 valid plan proposals")

        return PlanBundle(
            destination_recommendation=recommendation,
            style_options=[str(item) for item in style_options[:3]],
            plans=plans,
        )

    def _build_selection_bundle_adk(self, selected_plan: PlanProposal, prefs: TripPreferences) -> SelectionBundle:
        day_count = self._trip_day_count(
            prefs.start_date,
            prefs.end_date,
            self.settings.max_itinerary_days,
        )
        prompt = (
            "You are a travel planning agent. "
            "Return only valid JSON with keys hotels and itinerary_days. "
            f"hotels must contain exactly {day_count} objects, one per itinerary day. "
            "Each hotel object must contain day_number, reason, and options. "
            "Each options array must contain exactly 3 objects with name, rating, price, reason. "
            f"itinerary_days must contain exactly {day_count} strings. "
            f"Selected plan: {selected_plan.model_dump_json()} "
            f"User preferences: {prefs.model_dump_json()}"
        )

        payload = self._run_agents_cli_json(prompt)
        hotels_data = payload.get("hotels")
        days_data = payload.get("itinerary_days")

        if not isinstance(hotels_data, list) or len(hotels_data) < day_count:
            raise RuntimeOrchestrationError("Missing or invalid hotels from adk_cli")
        if not isinstance(days_data, list) or len(days_data) < day_count:
            raise RuntimeOrchestrationError("Missing or invalid itinerary_days from adk_cli")

        hotels: list[DailyHotelRecommendation] = []
        for entry in hotels_data[:day_count]:
            if not isinstance(entry, dict):
                continue
            options_data = entry.get("options")
            if not isinstance(options_data, list) or len(options_data) < 3:
                continue

            options: list[HotelRecommendation] = []
            for option in options_data[:3]:
                if not isinstance(option, dict):
                    continue
                options.append(
                    HotelRecommendation(
                        name=str(option.get("name") or "Hotel"),
                        rating=self._coerce_float(option.get("rating"), default=4.2),
                        price=self._coerce_float(option.get("price"), default=180.0),
                        reason=str(option.get("reason") or "Matched to the day's trip conditions."),
                    )
                )

            if len(options) < 3:
                continue

            hotels.append(
                DailyHotelRecommendation(
                    day_number=int(entry.get("day_number") or len(hotels) + 1),
                    reason=str(entry.get("reason") or "Aligned with the day's transit and pacing needs."),
                    options=options,
                )
            )

        if len(hotels) < day_count:
            raise RuntimeOrchestrationError("ADK response did not contain valid day-specific hotels")

        itinerary = Itinerary(days=self._coerce_timetable(days_data[:day_count]))
        return SelectionBundle(hotels=hotels, itinerary=itinerary)

    @staticmethod
    def _coerce_timetable(raw_days: list[object]) -> list[ItineraryDay]:
        timetable: list[ItineraryDay] = []

        for index, day in enumerate(raw_days, start=1):
            if isinstance(day, dict):
                day_number = int(day.get("day_number") or index)
                items_data = day.get("items")
                if isinstance(items_data, list):
                    items: list[ItineraryItem] = []
                    for item in items_data:
                        if not isinstance(item, dict):
                            continue
                        items.append(
                            ItineraryItem(
                                time=str(item.get("time") or "Morning"),
                                activity=str(item.get("activity") or "Planned activity"),
                            )
                        )
                    if items:
                        timetable.append(ItineraryDay(day_number=day_number, items=items))
                        continue

            text = str(day)
            timetable.append(
                ItineraryDay(
                    day_number=index,
                    items=[ItineraryItem(time="Morning", activity=text)],
                )
            )

        return timetable

    @staticmethod
    def _coerce_float(value: object, default: float) -> float:
        if value is None:
            return default
        if isinstance(value, (int, float)):
            return float(value)

        text = str(value).strip()
        if not text:
            return default

        match = re.search(r"-?\d+(?:\.\d+)?", text.replace(",", ""))
        if not match:
            return default

        try:
            return float(match.group(0))
        except ValueError:
            return default

    @staticmethod
    def _trip_day_count(
        start_date: str | None,
        end_date: str | None,
        max_days: int = 5,
    ) -> int:
        if not start_date or not end_date:
            return min(3, max_days)

        try:
            start = date.fromisoformat(start_date)
            end = date.fromisoformat(end_date)
        except ValueError:
            return min(3, max_days)

        duration = (end - start).days + 1
        if duration < 1:
            return min(3, max_days)
        return min(duration, max_days)

    def _run_agents_cli_json(self, prompt: str) -> dict:
        try:
            result = subprocess.run(
                [self.settings.agents_cli_path, "run", prompt],
                capture_output=True,
                text=True,
                timeout=self.settings.agents_cli_timeout_seconds,
                check=False,
            )
        except FileNotFoundError as exc:
            raise RuntimeOrchestrationError("agents-cli is not installed or not on PATH") from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeOrchestrationError("agents-cli run timed out") from exc

        if result.returncode != 0:
            stderr = result.stderr.strip() or "unknown error"
            raise RuntimeOrchestrationError(f"agents-cli run failed: {stderr}")

        parsed = self._extract_json_object(result.stdout)
        if not isinstance(parsed, dict):
            raise RuntimeOrchestrationError("agents-cli output was not a JSON object")
        return parsed

    @staticmethod
    def _extract_json_object(raw_text: str) -> dict:
        decoder = json.JSONDecoder()
        candidates: list[dict] = []
        for idx, char in enumerate(raw_text):
            if char != "{":
                continue
            try:
                candidate, _ = decoder.raw_decode(raw_text[idx:])
                if isinstance(candidate, dict):
                    candidates.append(candidate)
            except json.JSONDecodeError:
                continue

        if not candidates:
            raise RuntimeOrchestrationError("Could not find a JSON object in agents-cli output")

        # agents-cli output can include user input JSON before the final agent answer.
        # Prefer payloads that look like orchestration results.
        expected_keys = {
            "destination_recommendation",
            "style_options",
            "plans",
            "hotels",
            "itinerary_days",
        }
        for candidate in reversed(candidates):
            if expected_keys.intersection(candidate.keys()):
                return candidate

        # Fallback to the last parsed JSON object.
        return candidates[-1]
