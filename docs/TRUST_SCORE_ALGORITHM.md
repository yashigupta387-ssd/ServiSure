# Trust Score and Recommendation Algorithms

ServiSure uses a **transparent, rule-based** model. There is no machine learning: every number can be
traced back to bookings, reviews and complaints recorded by the platform, and every score is shown with
its breakdown.

- Calculator (pure function, no database): [`apps/trust_engine/calculator.py`](../apps/trust_engine/calculator.py)
- Database side (evidence, history, cache, explanations): [`apps/trust_engine/services.py`](../apps/trust_engine/services.py)
- Recommendation engine: [`apps/recommendations/engine.py`](../apps/recommendations/engine.py), explanations in [`explain.py`](../apps/recommendations/explain.py)

---

## 1. Trust Score

```
Trust Score = 0.25·Completion + 0.20·Punctuality + 0.20·Feedback
            + 0.15·Complaint  + 0.10·Cancellation + 0.10·Pricing
```

Every component is normalised to 0–100. All weights are in one dictionary (`WEIGHTS`) so that they can be
revised after a pilot.

| Component | Definition (0–100) | When there is no data | Weight |
|---|---|---|---|
| **Completion** | completed ÷ (completed + bookings cancelled **by the worker after accepting**) × 100. Customer cancellations do not count against the worker. | never missing once the threshold is met | 25% |
| **Punctuality** | share of completed jobs that were on time. *On time* = the customer answered "arrived on time = Yes" in the review; without a review, the job was started no later than 30 minutes after the scheduled time. | never missing once the threshold is met | 20% |
| **Feedback** | Bayesian average r̄ = (k·m + Σr) ÷ (k + n) with prior mean m = 3.5 and prior weight k = 3; Feedback = (r̄ − 1) ÷ 4 × 100. Only visible, booking-linked reviews count. | missing if the worker has no reviews | 20% |
| **Complaint** | 100 × (1 − min(1, 3 × upheld complaints ÷ completed jobs)). Open, under-review and dismissed complaints are ignored. | 100 if no upheld complaints | 15% |
| **Cancellation** | 100 × (1 − min(1, 2 × worker cancellations after accepting ÷ accepted bookings)) | 100 if no cancellations | 10% |
| **Pricing** | mean over completed jobs of pⱼ, where d = \|final − quoted\| ÷ quoted; pⱼ = 1 if d ≤ 0.10, otherwise max(0, 1 − (d − 0.10) ÷ 0.40); × 100 | missing if no job has a quoted price | 10% |

### Steps

1. Load the worker's bookings, the visible reviews linked to them and the complaints whose status is **Upheld**.
2. Let *n* = completed bookings. If *n* < **3** (`MIN_JOBS`), the score is `None` – shown as
   **"Not Enough Data Yet – n of 3 completed jobs"** – a history row is stored and the algorithm stops.
   New workers are therefore never shown as 0 and never penalised for having no history.
3. Compute the six components; a component without underlying data is `None`.
4. Drop the `None` components and divide each remaining weight by the sum of the remaining weights, so the
   weights again sum to 1 (**missing-data re-weighting**).
5. Score = Σ wᵢ·cᵢ, rounded to one decimal. Confidence: **Low** for 3–5 completed jobs, **Medium** for 6–14,
   **High** for 15 or more.
6. Store the score, components, evidence counts, confidence and trigger in `TrustScoreHistory`; update the
   cached `trust_score`, `completed_jobs`, `avg_rating` and `review_count` on `WorkerProfile`; notify the
   worker if the score changed.

### When it runs

| Trigger | Where |
|---|---|
| Booking completed, or cancelled by the worker | `apps/bookings/transitions.py::change_status` (after commit) |
| Review submitted / hidden / shown | `apps/reviews/services.py::submit_review`, Review admin actions |
| Complaint upheld (or an upheld complaint re-opened) | `apps/complaints/services.py::update_status` |
| Demonstration data | `python manage.py seed_demo` |
| Manual | `python manage.py recalculate_trust [worker_ids…]`, Worker admin action |

### Worked example (automated test TC-29)

A worker has 9 accepted bookings: 8 completed and 1 cancelled by the worker. Six reviews were received
(5, 4, 5, 4, 5, 3); 7 of the 8 jobs were on time; one complaint was upheld; 7 jobs were charged within 10%
of the quote and one was 30% above it.

| Component | Calculation | Value |
|---|---|---|
| Completion | 8 ÷ 9 × 100 | 88.9 |
| Punctuality | 7 ÷ 8 × 100 | 87.5 |
| Feedback | r̄ = (3×3.5 + 26) ÷ 9 = 4.06 → (4.06 − 1) ÷ 4 × 100 | 76.4 |
| Complaint | 100 × (1 − 3×1 ÷ 8) | 62.5 |
| Cancellation | 100 × (1 − 2×1 ÷ 9) | 77.8 |
| Pricing | (7×1 + 0.5) ÷ 8 × 100 | 93.8 |

Score = 0.25×88.9 + 0.20×87.5 + 0.20×76.4 + 0.15×62.5 + 0.10×77.8 + 0.10×93.8 = **81.5**, confidence
**Medium**. With no reviews, the available weights (0.80) would be rescaled to 0.3125, 0.25, 0.1875,
0.125 and 0.125.

**Complexity:** O(b + r + c) time for one worker with b bookings, r reviews and c complaints; it runs only
for the worker whose data changed.

### Fairness safeguards

- Bayesian smoothing: one early 5★ review cannot outrank a consistently good record.
- Only booking-linked reviews (one per completed booking, enforced by a unique key) are used.
- Complaints count only after an administrator **upholds** them; an unverified complaint is not proof.
- Customer cancellations never reduce the worker's score.
- "Not Enough Data Yet" instead of 0 for new workers; neutral treatment in recommendations (below).

---

## 2. Recommendation ranking

For each candidate provider six factors in [0, 1] are computed:

```
relevance = 0.20·f_cat + 0.25·f_area + 0.15·f_avail + 0.20·f_trust + 0.10·f_rating + 0.10·f_price
```

| Factor | Rule |
|---|---|
| f_cat | 1 if the worker offers the requested category; with no category: 1 for categories the customer booked before, otherwise 0.5 |
| f_area | 1 if the worker serves the selected locality, 0.5 if another locality in the same zone, 0 otherwise (0.5 for all when no locality is known) |
| f_avail | 1 if available and working on the requested day, 0.4 if available but not that day, 0 if unavailable |
| f_trust | Trust Score ÷ 100; **0.6 (neutral)** for Not Enough Data Yet |
| f_rating | (r̄ − 1) ÷ 4 with the same Bayesian average (0.625 with no reviews) |
| f_price | with budget B: 1 if price ≤ B else max(0, 1 − (price − B) ÷ B); without a budget the same rule against the median price of the candidates, with a floor of 0.3 |

**Fair-discovery rule.** A *new provider* has a complete profile and fewer than 3 completed jobs. If none
of the top N results is a new provider and an eligible one exists (offers the category, serves the locality
or its zone, is available), the best such provider is placed at **position N** with the badge
**"New on ServiSure"**. N = 6 for dashboard recommendations and 12 (one page) for search.

**Explanations.** The two or three factors with the largest weighted contribution (and a favourable value)
are turned into a sentence, e.g.
*"Recommended because this provider offers plumbing services in Alpha 1 and has a Trust Score of 93.0 from
8 completed jobs."*

**Complexity:** O(k log k) for k candidates; candidates, categories and areas are fetched with one query
plus two prefetches, so the number of queries does not grow with k.
