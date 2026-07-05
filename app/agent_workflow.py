from dataclasses import dataclass
from datetime import date
from typing import List

from app.schemas import (
    DestinationRecommendation,
    Itinerary,
    ItineraryDay,
    ItineraryItem,
    PlanProposal,
    TripPreferences,
)


@dataclass
class PlanBundle:
    destination_recommendation: DestinationRecommendation
    style_options: List[str]
    plans: List[PlanProposal]


@dataclass
class SelectionBundle:
    itinerary: Itinerary


class IntakeAgent:
    """Normalizes user preferences before downstream planning."""

    def run(self, prefs: TripPreferences) -> TripPreferences:
        normalized_destination = prefs.destination.strip() if prefs.destination else None
        normalized_preferences = prefs.preferences.strip().lower() if prefs.preferences else None

        return TripPreferences(
            destination=normalized_destination,
            start_date=prefs.start_date,
            end_date=prefs.end_date,
            budget=None,
            travelers=prefs.travelers,
            trip_type=prefs.trip_type,
            travel_style=prefs.travel_style,
            transportation_preference=prefs.transportation_preference,
            preferences=normalized_preferences,
            notes=prefs.notes,
        )


class DestinationAgent:
    """Recommends a destination context and candidate travel styles."""

    def run(self, prefs: TripPreferences) -> tuple[DestinationRecommendation, List[str]]:
        destination = prefs.destination or "Flexible destination"

        if prefs.trip_type and "family" in prefs.trip_type.lower():
            styles = ["Family comfort", "Balanced explorer", "Relaxed city break"]
        elif prefs.travel_style and "adventure" in prefs.travel_style.lower():
            styles = ["Adventure focus", "Balanced explorer", "Nature intensive"]
        else:
            styles = ["Balanced explorer", "Relaxed city break", "Adventure focus"]

        recommendation = DestinationRecommendation(
            name=destination,
            reason="Selected based on stated preferences and travel constraints.",
        )
        return recommendation, styles


class PlannerAgent:
    """Builds three plan proposals with explicit travel trade-offs."""

    def run(self, prefs: TripPreferences, styles: List[str]) -> List[PlanProposal]:
        destination = prefs.destination or "Selected destination"
        plans: List[PlanProposal] = []

        for idx, style in enumerate(styles[:3], start=1):
            summary = (
                f"{style} plan for {destination}. "
                f"Includes seasonal fit notes, transportation guidance, and pacing trade-offs."
            )
            plans.append(
                PlanProposal(
                    id=idx,
                    title=f"{destination} - {style}",
                    summary=summary,
                    score=round(0.62 + 0.12 * idx, 2),
                )
            )

        return plans


class ItineraryAgent:
    """Creates day-by-day itinerary guidance for the selected plan."""

    def run(
        self,
        selected_plan: PlanProposal,
        prefs: TripPreferences,
        max_days: int = 5,
    ) -> Itinerary:
        destination = prefs.destination or "the destination"
        day_count = _trip_day_count(prefs.start_date, prefs.end_date, max_days=max_days)
        return Itinerary(
            days=_build_itinerary_days(destination, day_count)
        )


class TripOrchestrator:
    """Connects stage agents into a single planning pipeline."""

    def __init__(self, max_itinerary_days: int = 5) -> None:
        self.intake_agent = IntakeAgent()
        self.destination_agent = DestinationAgent()
        self.planner_agent = PlannerAgent()
        self.itinerary_agent = ItineraryAgent()
        self.max_itinerary_days = max(1, max_itinerary_days)

    def build_plan_bundle(self, prefs: TripPreferences) -> tuple[TripPreferences, PlanBundle]:
        normalized = self.intake_agent.run(prefs)
        destination_recommendation, styles = self.destination_agent.run(normalized)
        plans = self.planner_agent.run(normalized, styles)
        return normalized, PlanBundle(
            destination_recommendation=destination_recommendation,
            style_options=styles,
            plans=plans,
        )

    def build_selection_bundle(self, selected_plan: PlanProposal, prefs: TripPreferences) -> SelectionBundle:
        itinerary = self.itinerary_agent.run(
            selected_plan,
            prefs,
            max_days=self.max_itinerary_days,
        )
        return SelectionBundle(itinerary=itinerary)


def _trip_day_count(start_date: str | None, end_date: str | None, max_days: int = 5) -> int:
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


def _build_itinerary_days(
    destination: str,
    day_count: int,
) -> list[ItineraryDay]:
    if day_count <= 0:
        day_count = 3

    days: list[ItineraryDay] = []

    for day_number in range(1, day_count + 1):
        if day_number == 1:
            days.append(
                ItineraryDay(
                    day_number=day_number,
                    items=[
                        ItineraryItem(time="Morning", activity=f"Arrive in {destination} and settle in."),
                        ItineraryItem(time="Afternoon", activity=f"Take local transit to central {destination} and explore preserved historic streets."),
                        ItineraryItem(time="Evening", activity="Dinner at a local specialty restaurant near the hotel district."),
                    ],
                )
            )
        elif day_number == day_count:
            days.append(
                ItineraryDay(
                    day_number=day_number,
                    items=[
                        ItineraryItem(time="Morning", activity="Slow morning and neighborhood cafe stop."),
                        ItineraryItem(time="Afternoon", activity="Flexible final activity block for last-minute attractions or shopping."),
                        ItineraryItem(time="Evening", activity="Prepare for departure and final evening stroll."),
                    ],
                )
            )
        else:
            days.append(
                ItineraryDay(
                    day_number=day_number,
                    items=[
                        ItineraryItem(time="Morning", activity="Depart for signature attractions using the preferred transport mode."),
                        ItineraryItem(time="Afternoon", activity="Lunch and cultural district stroll."),
                        ItineraryItem(time="Evening", activity="Return to your area and evening free time."),
                    ],
                )
            )

    return days
