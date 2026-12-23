"""
Explainable recommendation engine (report Section 3.5.2).

A knowledge-based ranking. For each candidate worker six factors in [0, 1] are
computed and combined:

    relevance = 0.20 f_cat + 0.25 f_area + 0.15 f_avail
              + 0.20 f_trust + 0.10 f_rating + 0.10 f_price

followed by a fair-discovery rule that reserves position N for an eligible new
provider, and an explanation sentence for every result. This is a transparent
rule-based method, not machine learning.
"""
from dataclasses import dataclass, field
from datetime import date as date_cls
from decimal import Decimal
from statistics import median

from django.conf import settings
from django.utils import timezone

from apps.trust_engine.calculator import bayes_avg_from_summary

from .explain import explain

W = {"category": 0.20, "area": 0.25, "availability": 0.15, "trust": 0.20, "rating": 0.10, "price": 0.10}
NEUTRAL_TRUST = 0.6
PRICE_FLOOR_NO_BUDGET = 0.3
NEW_PROVIDER_MAX_JOBS = 3


@dataclass
class Context:
    category: object = None          # ServiceCategory or None
    area: object = None              # ServiceArea or None
    date: date_cls | None = None     # requested day (defaults to today)
    budget: Decimal | None = None
    customer: object = None          # User or None
    nearby_only: bool = False        # restrict candidates to the area or its zone
    exclude_user_id: int | None = None
    booked_category_ids: set = field(default_factory=set)

    def __post_init__(self):
        if self.date is None:
            self.date = timezone.localdate()
        if self.customer is not None and getattr(self.customer, "is_authenticated", False):
            from apps.bookings.models import Booking

            self.booked_category_ids = set(
                Booking.objects.filter(customer=self.customer).values_list("category_id", flat=True)
            )
            self.exclude_user_id = self.customer.pk


@dataclass
class Rec:
    worker: object
    score: float
    factors: dict
    contributions: dict
    price: Decimal
    fair_discovery: bool = False
    reason: str = ""

    @property
    def is_new(self):
        return self.worker.completed_jobs < NEW_PROVIDER_MAX_JOBS


# ---------------------------------------------------------------------------
# Candidate selection (one query with joins + prefetches)
# ---------------------------------------------------------------------------
def candidates(ctx):
    from apps.workers.models import WorkerProfile

    qs = WorkerProfile.objects.listed().select_related("user").prefetch_related(
        "services__category", "service_areas__area"
    )
    if ctx.category is not None:
        qs = qs.filter(services__category=ctx.category)
    if ctx.nearby_only and ctx.area is not None:
        qs = qs.filter(service_areas__area__zone=ctx.area.zone)
    if ctx.exclude_user_id:
        qs = qs.exclude(user_id=ctx.exclude_user_id)
    return list(qs.distinct())


# ---------------------------------------------------------------------------
# Factors, each in [0, 1]
# ---------------------------------------------------------------------------
def _area_objs(worker):
    return [link.area for link in worker.service_areas.all()]


def _category_ids(worker):
    return {ws.category_id for ws in worker.services.all()}


def f_category(worker, ctx):
    cats = _category_ids(worker)
    if ctx.category is not None:
        return 1.0 if ctx.category.id in cats else 0.0
    return 1.0 if cats & ctx.booked_category_ids else 0.5


def f_area(worker, ctx):
    if ctx.area is None:
        return 0.5
    areas = _area_objs(worker)
    if any(a.id == ctx.area.id for a in areas):
        return 1.0
    if any(a.zone == ctx.area.zone for a in areas):
        return 0.5
    return 0.0


def f_availability(worker, ctx):
    if not worker.is_available:
        return 0.0
    return 1.0 if worker.works_on(ctx.date) else 0.4


def f_trust(worker):
    return float(worker.trust_score) / 100 if worker.trust_score is not None else NEUTRAL_TRUST


def f_rating(worker):
    return (bayes_avg_from_summary(worker.avg_rating, worker.review_count) - 1) / 4


def f_price(price, reference, floor=0.0):
    if reference is None or reference <= 0:
        return 1.0
    price, reference = float(price), float(reference)
    if price <= reference:
        return 1.0
    return max(floor, 1 - (price - reference) / reference)


def score_candidates(ctx, workers=None):
    """Score and sort all candidates by relevance (no fair-discovery yet)."""
    workers = candidates(ctx) if workers is None else workers
    prices = {w.pk: w.price_for(ctx.category) for w in workers}
    if ctx.budget:
        reference, floor = ctx.budget, 0.0
    else:
        positive = [float(p) for p in prices.values() if p and p > 0]
        reference, floor = (median(positive) if positive else None), PRICE_FLOOR_NO_BUDGET

    ranked = []
    for w in workers:
        f = {
            "category": f_category(w, ctx),
            "area": f_area(w, ctx),
            "availability": f_availability(w, ctx),
            "trust": f_trust(w),
            "rating": f_rating(w),
            "price": f_price(prices[w.pk], reference, floor),
        }
        contrib = {k: W[k] * v for k, v in f.items()}
        ranked.append(Rec(w, round(100 * sum(contrib.values()), 1), f, contrib, prices[w.pk]))
    ranked.sort(key=lambda r: (r.score, r.worker.completed_jobs, -r.worker.pk), reverse=True)
    return ranked


def _eligible_new(rec, ctx):
    """A new provider with a complete profile who offers the category and serves the locality or its zone."""
    if not rec.is_new or not rec.worker.is_available:
        return False
    if ctx.category is not None and rec.factors["category"] < 1:
        return False
    if ctx.area is not None and rec.factors["area"] < 0.5:
        return False
    return True


def apply_fair_discovery(ranked, ctx, limit):
    top = ranked[:limit]
    if len(ranked) <= limit or any(r.is_new for r in top):
        return top
    for rec in ranked[limit:]:
        if _eligible_new(rec, ctx):
            rec.fair_discovery = True
            top[limit - 1] = rec
            break
    return top


def recommend(ctx, limit=None):
    """Top-N explainable recommendations for the given context."""
    limit = limit or settings.SERVISURE["RECOMMENDATION_LIMIT"]
    ranked = score_candidates(ctx)
    top = apply_fair_discovery(ranked, ctx, limit)
    for rec in top:
        rec.reason = explain(rec, ctx)
    return top
