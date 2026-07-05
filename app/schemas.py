from pydantic import BaseModel, Field
from typing import List, Optional


class TripPreferences(BaseModel):
    destination: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    budget: Optional[float] = None
    travelers: Optional[int] = None
    trip_type: Optional[str] = None
    travel_style: Optional[str] = None
    transportation_preference: Optional[str] = None
    preferences: Optional[str] = None
    notes: Optional[str] = None


class DestinationRecommendation(BaseModel):
    name: str
    reason: Optional[str] = None


class PlanProposal(BaseModel):
    id: int
    title: str
    summary: str
    score: Optional[float] = None


class ItineraryItem(BaseModel):
    time: str
    activity: str


class ItineraryDay(BaseModel):
    day_number: int
    items: List[ItineraryItem]


class Itinerary(BaseModel):
    days: List[ItineraryDay]


class HotelRecommendation(BaseModel):
    name: str
    rating: Optional[float] = None
    price: Optional[float] = None
    reason: Optional[str] = None
    homepage_url: Optional[str] = None


class DailyHotelRecommendation(BaseModel):
    day_number: int
    reason: str
    options: List[HotelRecommendation]


class PlanSelection(BaseModel):
    plan_id: int


class HotelSelection(BaseModel):
    hotel_name: str
