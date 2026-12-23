"""
Suspicious-activity rules for the administrator dashboard.

The rules are deliberately simple and only bring records to an administrator's
attention; a flag is not proof of misconduct.
  (a) same customer–worker pair with 3+ completed bookings within 7 days (possible review farming)
  (b) worker with 2+ upheld complaints in 30 days
  (c) worker whose cancellation rate after acceptance exceeds 30% over at least 5 accepted bookings
  (d) customer who cancelled 3+ bookings within 7 days
"""
from collections import defaultdict
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from apps.bookings.models import Booking, BookingStatus, Side
from apps.complaints.models import Complaint, ComplaintStatus
from apps.workers.models import WorkerProfile


def _pair_farming(now):
    since = now - timedelta(days=30)
    flags = []
    by_pair = defaultdict(list)
    for b in Booking.objects.filter(status=BookingStatus.COMPLETED, completed_at__gte=since).values(
        "customer_id", "worker_id", "completed_at"
    ):
        by_pair[(b["customer_id"], b["worker_id"])].append(b["completed_at"])
    for (customer_id, worker_id), times in by_pair.items():
        times.sort()
        for i in range(len(times) - 2):
            if times[i + 2] - times[i] <= timedelta(days=7):
                flags.append({"customer_id": customer_id, "worker_id": worker_id})
                break
    return flags


def collect_flags(now=None):
    now = now or timezone.now()
    flags = []
    workers = {w.pk: w for w in WorkerProfile.objects.select_related("user")}
    from django.contrib.auth import get_user_model

    User = get_user_model()

    for f in _pair_farming(now):
        w = workers.get(f["worker_id"])
        c = User.objects.filter(pk=f["customer_id"]).first()
        flags.append({
            "rule": "Possible review farming",
            "severity": "warning",
            "detail": f"{c} and {w} have 3 or more completed bookings within 7 days.",
            "link": f"/admin/bookings/booking/?worker__id__exact={f['worker_id']}&customer__id__exact={f['customer_id']}",
        })

    upheld = (Complaint.objects.filter(status=ComplaintStatus.UPHELD, resolved_at__gte=now - timedelta(days=30))
              .values("booking__worker_id").annotate(n=Count("id")).filter(n__gte=2))
    for row in upheld:
        w = workers.get(row["booking__worker_id"])
        flags.append({
            "rule": "Repeated upheld complaints",
            "severity": "danger",
            "detail": f"{w} has {row['n']} upheld complaints in the last 30 days.",
            "link": f"/admin/workers/workerprofile/{row['booking__worker_id']}/change/",
        })

    cancel_stats = (Booking.objects.filter(accepted_at__isnull=False).values("worker_id").annotate(
        accepted=Count("id"),
        cancelled=Count("id", filter=Q(status=BookingStatus.CANCELLED, cancelled_by=Side.WORKER)),
    ).filter(accepted__gte=5))
    for row in cancel_stats:
        rate = row["cancelled"] / row["accepted"]
        if rate > 0.30:
            w = workers.get(row["worker_id"])
            flags.append({
                "rule": "High cancellation rate",
                "severity": "warning",
                "detail": f"{w} cancelled {row['cancelled']} of {row['accepted']} accepted bookings ({rate:.0%}).",
                "link": f"/admin/workers/workerprofile/{row['worker_id']}/change/",
            })

    cust = (Booking.objects.filter(status=BookingStatus.CANCELLED, cancelled_by=Side.CUSTOMER,
                                   closed_at__gte=now - timedelta(days=7))
            .values("customer_id").annotate(n=Count("id")).filter(n__gte=3))
    for row in cust:
        c = User.objects.filter(pk=row["customer_id"]).first()
        flags.append({
            "rule": "Frequent customer cancellations",
            "severity": "info",
            "detail": f"{c} cancelled {row['n']} bookings in the last 7 days.",
            "link": f"/admin/accounts/user/{row['customer_id']}/change/",
        })
    return flags
