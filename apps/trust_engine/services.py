"""
Database side of the trust engine: gathers one worker's evidence, calls the
pure calculator, stores a TrustScoreHistory row and refreshes the cached
values on WorkerProfile. Also builds the plain-language breakdown shown to users.
"""
from datetime import timedelta
from decimal import Decimal

from django.db import transaction

from apps.accounts.notifications import notify

from . import calculator as calc
from .models import Trigger, TrustScoreHistory

ON_TIME_GRACE = timedelta(minutes=30)


def gather_evidence(worker):
    """Read every booking, visible review and upheld complaint of one worker once: O(b + r + c)."""
    from apps.bookings.models import BookingStatus, Side
    from apps.complaints.models import Complaint, ComplaintStatus
    from apps.reviews.models import Review

    reviews = {r.booking_id: r for r in Review.objects.filter(worker=worker, is_visible=True)}
    ev = calc.Evidence()
    priced_consistent = 0
    for b in worker.bookings.all().only(
        "id", "status", "cancelled_by", "accepted_at", "started_at", "scheduled_at", "quoted_price", "final_price"
    ):
        if b.accepted_at is not None:
            ev.accepted += 1
        if b.status == BookingStatus.COMPLETED:
            ev.completed += 1
            review = reviews.get(b.id)
            if review is not None:
                on_time = review.arrived_on_time
            else:
                on_time = b.started_at is not None and b.started_at <= b.scheduled_at + ON_TIME_GRACE
            ev.on_time += int(on_time)
            if b.quoted_price is not None and b.quoted_price > 0 and b.final_price is not None:
                ev.prices.append((b.quoted_price, b.final_price))
                if calc.price_consistency(b.quoted_price, b.final_price) == 1.0:
                    priced_consistent += 1
        elif b.status == BookingStatus.CANCELLED and b.cancelled_by == Side.WORKER and b.accepted_at is not None:
            ev.worker_cancelled_after_accept += 1
    ev.ratings = [r.rating for r in reviews.values()]
    ev.upheld_complaints = Complaint.objects.filter(booking__worker=worker, status=ComplaintStatus.UPHELD).count()

    facts = {
        "completed": ev.completed,
        "accepted": ev.accepted,
        "worker_cancelled": ev.worker_cancelled_after_accept,
        "on_time": ev.on_time,
        "review_count": len(ev.ratings),
        "rating_sum": sum(ev.ratings),
        "plain_avg": round(sum(ev.ratings) / len(ev.ratings), 2) if ev.ratings else None,
        "bayes_avg": round(calc.bayes_avg(ev.ratings), 2) if ev.ratings else None,
        "upheld_complaints": ev.upheld_complaints,
        "priced_jobs": len(ev.prices),
        "priced_consistent": priced_consistent,
        "min_jobs": calc.MIN_JOBS,
    }
    return ev, facts


def _dec(value):
    return None if value is None else Decimal(str(value))


def recalculate(worker_or_id, trigger=Trigger.MANUAL, notify_worker=True):
    """Recompute and store the Trust Score of one worker. Returns the new TrustScoreHistory row."""
    from apps.workers.models import WorkerProfile

    with transaction.atomic():
        worker_id = worker_or_id.pk if hasattr(worker_or_id, "pk") else worker_or_id
        worker = WorkerProfile.objects.select_for_update().select_related("user").get(pk=worker_id)
        ev, facts = gather_evidence(worker)
        result = calc.calculate(ev)
        facts["weights_used"] = result.weights_used

        old_score = worker.trust_score
        c = result.components
        row = TrustScoreHistory.objects.create(
            worker=worker,
            score=_dec(result.score),
            completion=_dec(c.get("completion")),
            punctuality=_dec(c.get("punctuality")),
            feedback=_dec(c.get("feedback")),
            complaint=_dec(c.get("complaint")),
            cancellation=_dec(c.get("cancellation")),
            pricing=_dec(c.get("pricing")),
            jobs_considered=result.completed,
            confidence=result.confidence,
            evidence=facts,
            trigger=trigger,
        )
        worker.trust_score = _dec(result.score)
        worker.trust_confidence = result.confidence
        worker.completed_jobs = ev.completed
        worker.review_count = len(ev.ratings)
        worker.avg_rating = _dec(facts["plain_avg"] or 0)
        worker.save(update_fields=[
            "trust_score", "trust_confidence", "completed_jobs", "review_count", "avg_rating", "updated_at",
        ])
        if notify_worker and trigger != Trigger.SEED and worker.trust_score != old_score:
            if worker.trust_score is None:
                msg = f"Your Trust Score is not shown yet: {ev.completed} of {calc.MIN_JOBS} completed jobs."
            else:
                msg = f"Your Trust Score is now {worker.trust_score}."
            notify(worker.user, msg, "/worker/")
    return row


def latest(worker):
    return worker.trust_history.order_by("-created_at", "-id").first()


def _plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def explanation_for(key, facts):
    """One plain-language line per component, built from the stored evidence."""
    n = facts.get("completed", 0)
    if key == "completion":
        c = facts.get("worker_cancelled", 0)
        return f"Completed {n} of {n + c} accepted jobs" + (f" ({c} cancelled by the provider)" if c else "")
    if key == "punctuality":
        return f"Arrived on time for {facts.get('on_time', 0)} of {_plural(n, 'completed job')}"
    if key == "feedback":
        if not facts.get("review_count"):
            return "No reviews yet – not counted, other weights rescaled"
        return (f"{facts['plain_avg']}/5 average from {_plural(facts['review_count'], 'verified review')} "
                f"(smoothed to {facts['bayes_avg']} for fairness)")
    if key == "complaint":
        u = facts.get("upheld_complaints", 0)
        return "No upheld complaints" if not u else f"{_plural(u, 'upheld complaint')} across {_plural(n, 'job')}"
    if key == "cancellation":
        c = facts.get("worker_cancelled", 0)
        return ("No cancellations after accepting" if not c
                else f"{_plural(c, 'cancellation')} after accepting, out of {facts.get('accepted', 0)} accepted")
    if key == "pricing":
        if not facts.get("priced_jobs"):
            return "No priced jobs yet – not counted"
        return f"{facts['priced_consistent']} of {facts['priced_jobs']} jobs charged within 10% of the quote"
    return ""


def breakdown(worker):
    """
    Everything a page needs to show the score transparently:
    {'score', 'confidence', 'completed', 'min_jobs', 'components': [...], 'has_score'}.
    """
    row = latest(worker)
    facts = row.evidence if row else {"completed": worker.completed_jobs}
    comps = []
    for key, weight in calc.WEIGHTS.items():
        value = getattr(row, key) if row else None
        comps.append({
            "key": key,
            "label": calc.LABELS[key],
            "weight": int(weight * 100),
            "effective_weight": round(100 * (facts.get("weights_used") or {}).get(key, 0), 1),
            "value": value,
            "explanation": explanation_for(key, facts) if row and row.score is not None else "",
        })
    completed = facts.get("completed", worker.completed_jobs)
    return {
        "score": row.score if row else None,
        "has_score": bool(row and row.score is not None),
        "confidence": row.confidence if row else "none",
        "completed": completed,
        "min_jobs": calc.MIN_JOBS,
        "progress_pct": min(100, round(100 * completed / calc.MIN_JOBS)),
        "components": comps,
        "updated_at": row.created_at if row else None,
        "facts": facts,
    }
