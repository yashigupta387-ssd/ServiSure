# ServiSure – JSON API

ServiSure is primarily a server-rendered Django application. A small **read-only** JSON API, built with
Django REST Framework 3.16, is provided for charts, search suggestions and integration. All endpoints
return JSON and use Django's session authentication. Write operations (bookings, reviews, complaints)
deliberately go through the HTML forms so that CSRF protection, validation messages and the booking
state machine are applied in one place.

Base URL (development): `http://127.0.0.1:8000/api/`

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| GET | `/api/categories/` | public | Active service categories |
| GET | `/api/areas/` | public | Active localities of Greater Noida with their zone |
| GET | `/api/workers/?category=<slug>&q=<text>` | public | Up to 50 listed providers (public fields only) |
| GET | `/api/workers/<id>/trust/` | public | Trust Score, confidence, six-component breakdown with explanations, last 20 history rows |
| GET | `/api/recommendations/?category=<slug>&area=<id>` | public (personalised when logged in) | Ranked, explained recommendations |
| GET | `/api/me/trust-history/` | logged-in provider | The provider's own score history for charts |

Private data (phone numbers, addresses, verification documents) is never returned by the API.

## Examples

### `GET /api/workers/<id>/trust/`

```json
{
  "worker": 14,
  "score": 93.0,
  "status": "scored",
  "confidence": "medium",
  "completed_jobs": 8,
  "min_jobs": 3,
  "components": [
    {"key": "completion", "label": "Job completion", "weight": 25, "value": 100.0,
     "explanation": "Completed 8 of 8 accepted jobs"},
    {"key": "punctuality", "label": "Punctuality", "weight": 20, "value": 87.5,
     "explanation": "Arrived on time for 7 of 8 completed jobs"}
  ],
  "history": [{"created_at": "2026-12-10T11:00:00+05:30", "score": 93.0, "trigger": "seed"}]
}
```

For a provider with fewer than three completed jobs, `score` is `null` and `status` is
`"not_enough_data"` – the API never reports a new provider as 0.

### `GET /api/recommendations/?category=plumbing&area=1`

```json
[
  {
    "worker": {"id": 14, "name": "Ramesh Kumar", "trust_score": "93.0", "avg_rating": "4.50", "...": "..."},
    "relevance": 96.0,
    "reason": "Recommended because this provider offers plumbing services in Alpha 1 and has a Trust Score of 93.0 from 8 completed jobs.",
    "fair_discovery": false,
    "factors": {"category": 1.0, "area": 1.0, "availability": 1.0, "trust": 0.93, "rating": 0.817, "price": 1.0}
  }
]
```

`fair_discovery: true` marks the slot reserved for an eligible new provider (see
[TRUST_SCORE_ALGORITHM.md](TRUST_SCORE_ALGORITHM.md#recommendation-ranking)).

## Errors

| Status | Meaning |
|---|---|
| 403 | Not logged in (for `/api/me/…`) |
| 404 | Unknown or unlisted provider |
