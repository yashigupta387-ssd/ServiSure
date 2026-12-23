"""
ServiSure Trust Score calculator (report Section 3.5.1).

A pure, transparent rule-based model: no database access, no machine learning.
It receives simple counts and lists (Evidence) and returns a TrustResult, so it
can be unit-tested with hand-calculated examples.

    score = 0.25*Completion + 0.20*Punctuality + 0.20*Feedback
          + 0.15*Complaint  + 0.10*Cancellation + 0.10*Pricing

Every component is on a 0-100 scale. Components with no underlying data are
dropped and the remaining weights are rescaled so that they again sum to 1.
"""
from dataclasses import dataclass, field

WEIGHTS = {
    "completion": 0.25,
    "punctuality": 0.20,
    "feedback": 0.20,
    "complaint": 0.15,
    "cancellation": 0.10,
    "pricing": 0.10,
}
LABELS = {
    "completion": "Job completion",
    "punctuality": "Punctuality",
    "feedback": "Customer feedback",
    "complaint": "Complaint record",
    "cancellation": "Cancellation record",
    "pricing": "Pricing consistency",
}

MIN_JOBS = 3            # minimum completed bookings before a score is shown
PRIOR_MEAN = 3.5        # Bayesian prior mean rating
PRIOR_WEIGHT = 3        # Bayesian prior weight (in "virtual reviews")
COMPLAINT_PENALTY = 3   # each upheld complaint weighs like 3 bad jobs
CANCEL_PENALTY = 2      # each worker cancellation after acceptance counts double
PRICE_TOLERANCE = 0.10  # within ±10% of the quote is fully consistent
PRICE_BAND = 0.40       # beyond tolerance, consistency falls linearly to 0 over 40%


@dataclass
class Evidence:
    completed: int = 0                     # completed bookings (n)
    accepted: int = 0                      # bookings that were ever accepted
    worker_cancelled_after_accept: int = 0
    on_time: int = 0                       # completed bookings judged on time
    ratings: list = field(default_factory=list)   # visible, booking-linked review ratings
    upheld_complaints: int = 0
    prices: list = field(default_factory=list)    # (quoted, final) for completed jobs


@dataclass
class TrustResult:
    score: float | None
    completed: int
    components: dict
    confidence: str = "none"
    weights_used: dict = field(default_factory=dict)

    @property
    def has_score(self):
        return self.score is not None


def bayes_avg(ratings, prior_mean=PRIOR_MEAN, prior_weight=PRIOR_WEIGHT):
    """Average rating pulled towards the prior: (k*m + sum r) / (k + n)."""
    return (prior_weight * prior_mean + sum(ratings)) / (prior_weight + len(ratings))


def bayes_avg_from_summary(avg, count, prior_mean=PRIOR_MEAN, prior_weight=PRIOR_WEIGHT):
    """Same as bayes_avg when only the plain average and count are known."""
    return (prior_weight * prior_mean + float(avg) * count) / (prior_weight + count)


def price_consistency(quoted, final):
    """1.0 within ±10% of the quote, falling linearly to 0 at 50% deviation. None if no quote."""
    if quoted is None or final is None:
        return None
    quoted, final = float(quoted), float(final)
    if quoted <= 0:
        return None
    d = abs(final - quoted) / quoted
    if d <= PRICE_TOLERANCE:
        return 1.0
    return max(0.0, 1 - (d - PRICE_TOLERANCE) / PRICE_BAND)


def confidence_for(n):
    if n < MIN_JOBS:
        return "none"
    if n <= 5:
        return "low"
    if n <= 14:
        return "medium"
    return "high"


def _mean_or_none(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def compute_components(ev: Evidence):
    """The six components on a 0-100 scale; None where there is no data."""
    n = ev.completed
    if n == 0:
        return {k: None for k in WEIGHTS}
    cancelled = ev.worker_cancelled_after_accept
    accepted = max(ev.accepted, n + cancelled, 1)
    pricing = _mean_or_none([price_consistency(q, f) for q, f in ev.prices])
    return {
        "completion": 100 * n / (n + cancelled),
        "punctuality": 100 * min(ev.on_time, n) / n,
        "feedback": (bayes_avg(ev.ratings) - 1) / 4 * 100 if ev.ratings else None,
        "complaint": 100 * (1 - min(1, COMPLAINT_PENALTY * ev.upheld_complaints / n)),
        "cancellation": 100 * (1 - min(1, CANCEL_PENALTY * cancelled / accepted)),
        "pricing": pricing * 100 if pricing is not None else None,
    }


def calculate(ev: Evidence) -> TrustResult:
    n = ev.completed
    if n < MIN_JOBS:
        # Not Enough Data Yet: new workers are neither scored 0 nor penalised.
        return TrustResult(score=None, completed=n, components={k: None for k in WEIGHTS}, confidence="none")
    components = compute_components(ev)
    available = {k: v for k, v in components.items() if v is not None}
    total_w = sum(WEIGHTS[k] for k in available)
    weights_used = {k: WEIGHTS[k] / total_w for k in available}
    score = sum(weights_used[k] * v for k, v in available.items())
    rounded = {k: (round(v, 1) if v is not None else None) for k, v in components.items()}
    return TrustResult(
        score=round(score, 1),
        completed=n,
        components=rounded,
        confidence=confidence_for(n),
        weights_used={k: round(w, 4) for k, w in weights_used.items()},
    )
