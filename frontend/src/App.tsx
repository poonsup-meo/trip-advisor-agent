import { FormEvent, useMemo, useState } from 'react';

type TripForm = {
  destination: string;
  start_date: string;
  end_date: string;
  travelers: string;
  trip_type: string;
  travel_styles: string[];
  transportation_preference: string;
  preferences: string;
  notes: string;
};

type PlanProposal = {
  id: number;
  title: string;
  summary: string;
  score?: number;
};

type HotelOption = {
  name: string;
  rating?: number;
  price?: number;
  reason?: string;
  homepage_url?: string;
};

type ItineraryItem = {
  time: string;
  activity: string;
};

type ItineraryDay = {
  day_number: number;
  items: ItineraryItem[];
};

type DailyHotelRecommendation = {
  day_number: number;
  reason: string;
  options: HotelOption[];
};

type Itinerary = {
  days: ItineraryDay[];
};

type SubmitResponse = {
  user_id: number;
  style_options: string[];
  plans: PlanProposal[];
  destination_recommendation?: {
    name: string;
    reason?: string;
  };
};

type ManualReviewResponse = {
  status: 'manual_review';
  message: string;
  reason?: string;
  security?: {
    status?: string;
    severity?: string;
    matched_markers?: string[];
    redactions_applied?: boolean;
    redacted_categories?: string[];
  };
};

type SelectResponse = {
  hotels: DailyHotelRecommendation[];
  itinerary: Itinerary;
  selected_hotel?: HotelOption | null;
};

type HotelSelectResponse = {
  selected_hotel: HotelOption;
  itinerary: Itinerary;
};

const tripTypeOptions: Array<{ value: string; label: string }> = [
  { value: 'family', label: 'Family' },
  { value: 'couple', label: 'Couple / Romantic' },
  { value: 'friends', label: 'Friends / Group' },
  { value: 'solo', label: 'Solo' },
  { value: 'business', label: 'Business' },
  { value: 'celebration', label: 'Celebration' },
  { value: 'wellness', label: 'Wellness / Retreat' },
  { value: 'other', label: 'Other' },
];

const travelStyleOptions: Array<{ value: string; label: string }> = [
  { value: 'balanced', label: 'Balanced' },
  { value: 'relax', label: 'Relax' },
  { value: 'adventure', label: 'Adventure' },
  { value: 'culture', label: 'Culture' },
  { value: 'nature', label: 'Nature' },
  { value: 'luxury', label: 'Luxury' },
  { value: 'romantic', label: 'Romantic' },
  { value: 'foodie', label: 'Foodie' },
];

const transportationOptions: Array<{ value: string; label: string }> = [
  { value: 'public_transportation', label: 'Public Transportation' },
  { value: 'own_car', label: 'Own Car' },
  { value: 'rental_car', label: 'Rental Car' },
  { value: 'taxi_rideshare', label: 'Taxi / Rideshare' },
  { value: 'walking_cycling', label: 'Walking / Cycling' },
  { value: 'private_driver', label: 'Private Driver' },
  { value: 'mixed', label: 'Mixed / Flexible' },
];

const initialForm: TripForm = {
  destination: 'Kyoto, Japan',
  start_date: '2026-10-03',
  end_date: '2026-10-05',
  travelers: '2',
  trip_type: 'friends',
  travel_styles: ['balanced'],
  transportation_preference: 'public_transportation',
  preferences: 'museums, seafood, historic districts',
  notes: 'Prefer boutique stays and manageable daily pacing.',
};

function App() {
  const [form, setForm] = useState<TripForm>(initialForm);
  const [loading, setLoading] = useState(false);
  const [selectionLoading, setSelectionLoading] = useState(false);
  const [hotelSelectionLoading, setHotelSelectionLoading] = useState(false);
  const [error, setError] = useState('');
  const [submission, setSubmission] = useState<SubmitResponse | null>(null);
  const [manualReview, setManualReview] = useState<ManualReviewResponse | null>(null);
  const [selectedPlanId, setSelectedPlanId] = useState<number | null>(null);
  const [result, setResult] = useState<SelectResponse | null>(null);

  const stepLabel = useMemo(() => {
    if (result) return 'Done';
    if (manualReview) return 'Manual review';
    if (submission) return 'Choose a plan';
    return 'Build your trip';
  }, [manualReview, result, submission]);

  function updateField(
    field: Exclude<keyof TripForm, 'travel_styles'>,
    value: string,
  ) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  function toggleTravelStyle(style: string) {
    setForm((current) => {
      const hasStyle = current.travel_styles.includes(style);
      if (hasStyle) {
        const remaining = current.travel_styles.filter((item) => item !== style);
        return {
          ...current,
          travel_styles: remaining.length ? remaining : ['balanced'],
        };
      }
      return {
        ...current,
        travel_styles: [...current.travel_styles, style],
      };
    });
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    setError('');
    setResult(null);
    setManualReview(null);
    setSelectedPlanId(null);

    try {
      const response = await fetch('/api/questionnaire/submit', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          destination: form.destination,
          start_date: form.start_date,
          end_date: form.end_date,
          travelers: form.travelers ? Number(form.travelers) : null,
          trip_type: form.trip_type,
          travel_style: form.travel_styles.join(', '),
          transportation_preference: form.transportation_preference,
          preferences: form.preferences,
          notes: form.notes,
        }),
      });

      if (!response.ok) {
        throw new Error(`Submit failed: ${response.status}`);
      }

      const data = (await response.json()) as SubmitResponse | ManualReviewResponse;

      if ('status' in data && data.status === 'manual_review') {
        setManualReview(data);
        setSubmission(null);
        return;
      }

      setSubmission(data as SubmitResponse);
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : 'Failed to build trip.');
    } finally {
      setLoading(false);
    }
  }

  async function handleSelectPlan(planId: number) {
    if (!submission) {
      return;
    }

    setSelectedPlanId(planId);
    setSelectionLoading(true);
    setError('');

    try {
      const response = await fetch(`/api/plans/${submission.user_id}/select`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ plan_id: planId }),
      });

      if (!response.ok) {
        throw new Error(`Plan selection failed: ${response.status}`);
      }

      const data = (await response.json()) as SelectResponse;
      setResult({ ...data, selected_hotel: data.selected_hotel ?? null });
    } catch (selectError) {
      setError(selectError instanceof Error ? selectError.message : 'Failed to select plan.');
    } finally {
      setSelectionLoading(false);
    }
  }

  async function handleSelectHotel(hotelName: string) {
    if (!submission || !result) {
      return;
    }

    setHotelSelectionLoading(true);
    setError('');

    try {
      const response = await fetch(`/api/plans/${submission.user_id}/hotel`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ hotel_name: hotelName }),
      });

      if (!response.ok) {
        throw new Error(`Hotel selection failed: ${response.status}`);
      }

      const data = (await response.json()) as HotelSelectResponse;
      setResult((current) => {
        if (!current) {
          return current;
        }
        return {
          ...current,
          selected_hotel: data.selected_hotel,
          itinerary: data.itinerary,
        };
      });
    } catch (hotelError) {
      setError(hotelError instanceof Error ? hotelError.message : 'Failed to select hotel.');
    } finally {
      setHotelSelectionLoading(false);
    }
  }

  function resetFlow() {
    setSubmission(null);
    setManualReview(null);
    setResult(null);
    setSelectedPlanId(null);
    setError('');
  }

  return (
    <div className="app-shell">
      <div className="backdrop backdrop-one" />
      <div className="backdrop backdrop-two" />

      <main className="app-container">
        <section className="hero card">
          <div>
            <p className="eyebrow">ADK CLI-first travel planning</p>
            <h1>TripAdvisorAgent</h1>
            <p className="lede">
              Build a trip, review three plan options, then choose one to generate daily hotels and a day-by-day itinerary.
            </p>
          </div>
          <div className="hero-meta">
            <span className="pill">Step: {stepLabel}</span>
            <span className="pill muted">Default mode: adk_cli</span>
          </div>
        </section>

        {error ? <div className="alert">{error}</div> : null}

        <section className="card form-card">
          <div className="section-heading">
            <div>
              <h2>Trip questionnaire</h2>
              <p>Enter a few details, then review the generated plans.</p>
            </div>
            {submission ? (
              <button type="button" className="ghost-button" onClick={resetFlow}>
                Start over
              </button>
            ) : null}
          </div>

          <form className="form-grid" onSubmit={handleSubmit}>
            <label>
              Destination
              <input value={form.destination} onChange={(event) => updateField('destination', event.target.value)} />
            </label>
            <label>
              Start date
              <input type="date" value={form.start_date} onChange={(event) => updateField('start_date', event.target.value)} />
            </label>
            <label>
              End date
              <input type="date" value={form.end_date} onChange={(event) => updateField('end_date', event.target.value)} />
            </label>
            <label>
              Travelers
              <input value={form.travelers} onChange={(event) => updateField('travelers', event.target.value)} />
            </label>
            <label>
              Trip type
              <select value={form.trip_type} onChange={(event) => updateField('trip_type', event.target.value)}>
                {tripTypeOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Travel style
              <div className="multi-choice-grid">
                {travelStyleOptions.map((option) => (
                  <label key={option.value} className="choice-pill">
                    <input
                      type="checkbox"
                      checked={form.travel_styles.includes(option.value)}
                      onChange={() => toggleTravelStyle(option.value)}
                    />
                    <span>{option.label}</span>
                  </label>
                ))}
              </div>
            </label>
            <label>
              Transportation preference
              <select
                value={form.transportation_preference}
                onChange={(event) => updateField('transportation_preference', event.target.value)}
              >
                {transportationOptions.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="full-width">
              Preferences
              <textarea
                rows={3}
                value={form.preferences}
                onChange={(event) => updateField('preferences', event.target.value)}
              />
            </label>
            <label className="full-width">
              Notes
              <textarea rows={3} value={form.notes} onChange={(event) => updateField('notes', event.target.value)} />
            </label>

            <div className="actions full-width">
              <button type="submit" className="primary-button" disabled={loading}>
                {loading ? 'Building trip...' : 'Generate plans'}
              </button>
            </div>
          </form>
        </section>

        {manualReview ? (
          <section className="card results-card">
            <div className="section-heading">
              <div>
                <h2>Security review required</h2>
                <p>{manualReview.reason ?? 'Your request was routed to manual review before model execution.'}</p>
              </div>
              <span className="pill muted">Severity: {manualReview.security?.severity ?? 'unknown'}</span>
            </div>
            {manualReview.security?.status === 'security_event' ? (
              <div className="security-warning" role="alert">
                Warning: Potential prompt injection detected. The request was blocked before model execution and routed to manual review.
              </div>
            ) : null}
            <p>
              Matched markers:{' '}
              {(manualReview.security?.matched_markers && manualReview.security.matched_markers.length > 0)
                ? manualReview.security.matched_markers.join(', ')
                : 'none'}
            </p>
          </section>
        ) : null}

        {submission ? (
          <section className="card results-card">
            <div className="section-heading">
              <div>
                <h2>Three plan options</h2>
                <p>
                  Select one plan to generate daily hotel options and the final itinerary.
                </p>
              </div>
              <span className="pill">User ID {submission.user_id}</span>
            </div>

            <div className="style-row">
              {submission.style_options.map((style) => (
                <span key={style} className="style-chip">
                  {style}
                </span>
              ))}
            </div>

            <div className="grid cards-grid">
              {submission.plans.map((plan) => (
                <button
                  key={plan.id}
                  type="button"
                  className={`plan-card ${selectedPlanId === plan.id ? 'selected' : ''}`}
                  onClick={() => handleSelectPlan(plan.id)}
                  disabled={selectionLoading}
                >
                  <div className="plan-card-header">
                    <strong>{plan.title}</strong>
                    <span className="pill small">Score {plan.score?.toFixed(2)}</span>
                  </div>
                  <p>{plan.summary}</p>
                  <span className="plan-action">
                    {selectionLoading && selectedPlanId === plan.id ? 'Generating hotels and itinerary...' : 'Choose this plan'}
                  </span>
                </button>
              ))}
            </div>
          </section>
        ) : null}

        {result ? (
          <section className="card results-card">
            <div className="section-heading">
              <div>
                <h2>Hotels by day and itinerary</h2>
                <p>Each day includes hotel options plus the reason behind the recommendation.</p>
              </div>
            </div>

            <div className="stack">
              {result.hotels.map((day) => (
                <article key={day.day_number} className="day-card">
                  <div className="section-heading compact">
                    <h3>Day {day.day_number}</h3>
                    <p>{day.reason}</p>
                  </div>
                  <div className="hotel-grid">
                    {day.options.map((hotel) => (
                      <div key={hotel.name} className="hotel-card">
                        <strong>{hotel.name}</strong>
                        <p>{hotel.reason}</p>
                        <span className="meta">
                          {hotel.rating?.toFixed(1)} rating · ${hotel.price?.toFixed(0)}
                        </span>
                        {hotel.homepage_url ? (
                          <p>
                            <a href={hotel.homepage_url} target="_blank" rel="noreferrer">
                              Hotel homepage
                            </a>
                          </p>
                        ) : null}
                        <button
                          type="button"
                          className="ghost-button"
                          onClick={() => handleSelectHotel(hotel.name)}
                          disabled={hotelSelectionLoading}
                        >
                          {result.selected_hotel?.name === hotel.name ? 'Selected hotel' : 'Select this hotel'}
                        </button>
                      </div>
                    ))}
                  </div>
                </article>
              ))}
            </div>

            <div className="itinerary-panel">
              <h3>Itinerary</h3>
              {result.selected_hotel ? (
                <p className="meta">Using hotel: {result.selected_hotel.name}</p>
              ) : null}
              <div className="stack">
                {result.itinerary.days.map((day) => (
                  <article key={day.day_number} className="day-card">
                    <h4>Day {day.day_number}</h4>
                    <table>
                      <tbody>
                        {day.items.map((item) => (
                          <tr key={`${day.day_number}-${item.time}-${item.activity}`}>
                            <td><strong>{item.time}</strong></td>
                            <td>{item.activity}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </article>
                ))}
              </div>
            </div>

            <div className="actions">
              <button type="button" className="primary-button" onClick={resetFlow}>
                Plan another trip
              </button>
            </div>
          </section>
        ) : null}
      </main>
    </div>
  );
}

export default App;
