"""
Plain ORM helpers that build ServiSure test data (no third-party factory library).

Every helper accepts keyword overrides so a test states only what matters to it.
"""
from datetime import timedelta
from decimal import Decimal
from itertools import count

from django.utils import timezone

from apps.accounts.models import Role, User
from apps.bookings.models import Booking, BookingEvent, BookingStatus, Side
from apps.complaints.models import Complaint, ComplaintStatus, ComplaintType
from apps.reviews.models import Review
from apps.services.models import ServiceArea, ServiceCategory
from apps.workers.models import WorkerProfile, WorkerService, WorkerServiceArea

PASSWORD = "Str0ng-Pass!2026"

_seq = count(1)


def _n():
    return next(_seq)


# ---------------------------------------------------------------------------
# Users and roles
# ---------------------------------------------------------------------------
def make_user(email=None, password=PASSWORD, roles=(Role.CUSTOMER,), first_name="Test", last_name="User", **extra):
    n = _n()
    user = User.objects.create_user(
        email=email or f"user{n}@example.com", password=password, first_name=first_name, last_name=last_name, **extra
    )
    for role in roles:
        user.add_role(role)
    return user


def make_customer(**kw):
    kw.setdefault("first_name", "Customer")
    return make_user(roles=(Role.CUSTOMER,), **kw)


def make_admin(**kw):
    n = _n()
    kw.setdefault("email", f"admin{n}@example.com")
    kw.setdefault("first_name", "Admin")
    user = User.objects.create_superuser(password=kw.pop("password", PASSWORD), **kw)
    return user


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------
def make_category(name=None, slug=None, **extra):
    n = _n()
    name = name or f"Category {n}"
    slug = slug or name.lower().replace(" ", "-")
    obj, _ = ServiceCategory.objects.get_or_create(slug=slug, defaults={"name": name, **extra})
    return obj


def make_area(name=None, zone="Alpha", **extra):
    n = _n()
    name = name or f"Area {n}"
    obj, _ = ServiceArea.objects.get_or_create(name=name, defaults={"zone": zone, **extra})
    return obj


# ---------------------------------------------------------------------------
# Workers
# ---------------------------------------------------------------------------
def make_worker(user=None, categories=(), areas=(), headline="Experienced home-service professional",
                price=Decimal("500"), trust_score=None, completed_jobs=0, avg_rating=Decimal("0"), review_count=0,
                **profile_fields):
    """
    A WorkerProfile with a Worker-role user. categories is a list of ServiceCategory or
    (category, price) pairs; areas is a list of ServiceArea. With a headline, at least one
    category and one area the profile is "listed" in search.
    """
    if user is None:
        user = make_user(roles=(Role.WORKER,), first_name=profile_fields.pop("first_name", "Worker"),
                         last_name=profile_fields.pop("last_name", f"No{_n()}"))
    else:
        user.add_role(Role.WORKER)
    profile, _ = WorkerProfile.objects.get_or_create(user=user)
    profile.headline = headline
    profile.base_price = price
    profile.trust_score = trust_score
    if trust_score is not None:
        profile.trust_confidence = "medium"
    profile.completed_jobs = completed_jobs
    profile.avg_rating = avg_rating
    profile.review_count = review_count
    profile.working_days = profile_fields.pop("working_days", "0,1,2,3,4,5,6")
    for key, value in profile_fields.items():
        setattr(profile, key, value)
    profile.save()
    for item in categories:
        cat, cat_price = item if isinstance(item, tuple) else (item, price)
        WorkerService.objects.get_or_create(worker=profile, category=cat, defaults={"price": cat_price})
    for area in areas:
        WorkerServiceArea.objects.get_or_create(worker=profile, area=area)
    return profile


# ---------------------------------------------------------------------------
# Bookings
# ---------------------------------------------------------------------------
def make_booking(customer, worker, category=None, area=None, status=BookingStatus.PENDING, scheduled_at=None,
                 quoted_price=None, final_price=None, address="Flat 1204, Tower C, Test Society",
                 description="Kitchen tap leaking since yesterday", on_time=True, **extra):
    """
    A booking in any status with consistent timestamps. Completed bookings default to a
    final price equal to the quote and a start time within the on-time grace period.
    """
    now = timezone.now()
    category = category or worker.services.first().category
    area = area or worker.service_areas.first().area
    if scheduled_at is None:
        scheduled_at = now - timedelta(days=2) if status == BookingStatus.COMPLETED else now + timedelta(days=1)
    if quoted_price is None:
        quoted_price = worker.price_for(category)
    fields = dict(customer=customer, worker=worker, category=category, area=area, scheduled_at=scheduled_at,
                  quoted_price=quoted_price, address=address, description=description, status=status)
    if status in (BookingStatus.ACCEPTED, BookingStatus.IN_PROGRESS, BookingStatus.COMPLETED):
        fields["accepted_at"] = scheduled_at - timedelta(hours=12)
    if status in (BookingStatus.IN_PROGRESS, BookingStatus.COMPLETED):
        fields["started_at"] = scheduled_at + (timedelta(minutes=5) if on_time else timedelta(hours=2))
    if status == BookingStatus.COMPLETED:
        fields["completed_at"] = fields["started_at"] + timedelta(hours=1)
        fields["final_price"] = quoted_price if final_price is None else final_price
    if status in (BookingStatus.CANCELLED, BookingStatus.REJECTED):
        fields["closed_at"] = now
    fields.update(extra)
    booking = Booking.objects.create(**fields)
    BookingEvent.objects.create(booking=booking, from_status="", to_status=BookingStatus.PENDING, actor=customer)
    if status != BookingStatus.PENDING:
        BookingEvent.objects.create(booking=booking, from_status=BookingStatus.PENDING, to_status=status)
    return booking


def make_completed_bookings(worker, customer, n, **kw):
    return [make_booking(customer, worker, status=BookingStatus.COMPLETED, **kw) for _ in range(n)]


def make_worker_cancelled(customer, worker, **kw):
    """An accepted booking later cancelled by the worker (counts against the Trust Score)."""
    return make_booking(customer, worker, status=BookingStatus.CANCELLED, cancelled_by=Side.WORKER,
                        accepted_at=timezone.now() - timedelta(days=1), cancel_reason="Emergency", **kw)


def make_review(booking, rating=5, comment="Very good work, arrived on time and fixed the issue.",
                arrived_on_time=True, price_as_agreed=True, **extra):
    return Review.objects.create(booking=booking, customer=booking.customer, worker=booking.worker, rating=rating,
                                 comment=comment, arrived_on_time=arrived_on_time, price_as_agreed=price_as_agreed,
                                 **extra)


def make_complaint(booking, status=ComplaintStatus.OPEN, complaint_type=ComplaintType.LATE_ARRIVAL,
                   description="The provider arrived two hours late without informing me.", **extra):
    return Complaint.objects.create(booking=booking, raised_by=booking.customer, complaint_type=complaint_type,
                                    description=description, status=status, **extra)


def future_local(days=1, hour=11):
    """A timezone-aware future datetime and its datetime-local form string."""
    when = (timezone.localtime() + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
    return when, when.strftime("%Y-%m-%dT%H:%M")


def booking_post_data(category, area, when_str=None, address="Flat 1204, Tower C, Test Society",
                      description="Kitchen tap leaking since yesterday"):
    if when_str is None:
        _, when_str = future_local()
    return {"category": category.pk, "area": area.pk, "scheduled_at": when_str, "address": address,
            "description": description}
