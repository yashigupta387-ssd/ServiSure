"""
python manage.py seed_demo

Creates FICTIONAL demonstration data for Greater Noida: service categories,
localities, an administrator, customers, service providers, bookings in every
status, reviews and complaints. Every Trust Score is then produced by the real
trust engine from these fictional bookings — no score is typed in by hand.

The command is repeatable: it removes only the records it created (accounts
ending in @servisure.demo and their bookings) and creates them again.
"""
import random
from datetime import timedelta
from decimal import Decimal
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import Notification, Role, User
from apps.bookings.models import Booking, BookingEvent, BookingStatus as S, Side
from apps.complaints.models import Complaint, ComplaintStatus, ComplaintType
from apps.reviews.models import Review
from apps.services.models import ServiceArea, ServiceCategory
from apps.trust_engine.models import Trigger, TrustScoreHistory
from apps.trust_engine.services import recalculate
from apps.workers.models import PriceUnit, VerificationStatus, WorkerProfile, WorkerService, WorkerServiceArea

DEMO_DOMAIN = "@servisure.demo"
DEMO_PASSWORD = "ServiSure@2026"

CATEGORIES = [
    ("Plumbing", "plumbing", "droplet", "Leaks, taps, fittings, blockages and bathroom work"),
    ("Electrical", "electrical", "lightning-charge", "Wiring, switches, fans, lights and inverters"),
    ("AC Repair & Service", "ac-repair", "snow", "Servicing, gas refill and repair of air conditioners"),
    ("Carpentry", "carpentry", "hammer", "Furniture repair, doors, locks and modular fittings"),
    ("House Cleaning", "house-cleaning", "stars", "Deep cleaning of homes, kitchens and bathrooms"),
    ("Appliance Repair", "appliance-repair", "plug", "Washing machines, refrigerators, microwaves and geysers"),
    ("Painting", "painting", "palette", "Interior and exterior painting and touch-ups"),
    ("Pest Control", "pest-control", "bug", "Cockroach, termite and mosquito treatment"),
    ("RO & Water Purifier", "ro-purifier", "water", "Installation, filter change and RO servicing"),
]

# (locality, zone) – localities of Greater Noida grouped into zones for "nearby" matching.
AREAS = [
    ("Alpha 1", "Alpha–Beta"), ("Alpha 2", "Alpha–Beta"), ("Beta 1", "Alpha–Beta"), ("Beta 2", "Alpha–Beta"),
    ("Gamma 1", "Gamma–Delta"), ("Gamma 2", "Gamma–Delta"), ("Delta 1", "Gamma–Delta"), ("Delta 2", "Gamma–Delta"),
    ("Knowledge Park II", "Knowledge Park"), ("Knowledge Park III", "Knowledge Park"), ("Pari Chowk", "Knowledge Park"),
    ("Omicron 1", "Omicron–Mu"), ("Omicron 3", "Omicron–Mu"), ("Mu 1", "Omicron–Mu"),
    ("Gaur City", "Greater Noida West"), ("Techzone 4", "Greater Noida West"), ("Sector 16B", "Greater Noida West"),
]

CUSTOMERS = [
    ("customer1", "Aditi", "Sharma", "9810000001", "Alpha 1"),
    ("customer2", "Rohit", "Mehra", "9810000002", "Beta 1"),
    ("customer3", "Neha", "Gupta", "9810000003", "Gamma 1"),
    ("customer4", "Karan", "Malhotra", "9810000004", "Gaur City"),
    ("customer5", "Priya", "Nair", "9810000005", "Delta 1"),
    ("customer6", "Sameer", "Khan", "9810000006", "Knowledge Park III"),
]

# Worker specification. "plan" describes the fictional history the seed generates:
#   completed jobs, worker cancellations after accepting, P(on time), mean rating, P(price within 10%),
#   upheld / dismissed / open complaints.
WORKERS = [
    dict(key="worker1", first="Ramesh", last="Kumar", headline="Plumber – leak repair, bathroom & kitchen fittings",
         exp=9, base=350, verified=True, days="0,1,2,3,4,5", services=[("plumbing", 350, PriceUnit.VISIT)],
         areas=["Alpha 1", "Alpha 2", "Beta 1", "Beta 2"],
         plan=dict(completed=8, cancels=0, on_time=0.9, rating=4.5, price_ok=0.9, upheld=0, dismissed=1, open=0)),
    dict(key="worker2", first="Suresh", last="Yadav", headline="Senior plumber – pipelines, motors and water tanks",
         exp=14, base=400, verified=True, days="0,1,2,3,4,5,6", services=[("plumbing", 400, PriceUnit.VISIT), ("ro-purifier", 300, PriceUnit.VISIT)],
         areas=["Gamma 1", "Gamma 2", "Delta 1", "Alpha 2"],
         plan=dict(completed=16, cancels=1, on_time=0.85, rating=4.6, price_ok=0.95, upheld=0, dismissed=0, open=0)),
    dict(key="worker3", first="Imran", last="Khan", headline="Licensed electrician – wiring, fans, inverters",
         exp=11, base=300, verified=True, days="0,1,2,3,4,5", services=[("electrical", 300, PriceUnit.VISIT)],
         areas=["Alpha 1", "Beta 1", "Beta 2", "Gamma 1"],
         plan=dict(completed=12, cancels=0, on_time=0.95, rating=4.7, price_ok=1.0, upheld=0, dismissed=0, open=0)),
    dict(key="worker4", first="Vikas", last="Sharma", headline="Electrician – home wiring and appliance points",
         exp=6, base=250, verified=False, days="1,2,3,4,5,6", services=[("electrical", 250, PriceUnit.VISIT)],
         areas=["Knowledge Park II", "Knowledge Park III", "Pari Chowk"],
         plan=dict(completed=6, cancels=0, on_time=0.7, rating=4.0, price_ok=0.85, upheld=0, dismissed=0, open=1)),
    dict(key="worker5", first="Manoj", last="Vishwakarma", headline="Carpenter – furniture repair and modular fittings",
         exp=18, base=500, verified=True, days="0,1,2,3,4,5", services=[("carpentry", 500, PriceUnit.JOB)],
         areas=["Alpha 1", "Alpha 2", "Delta 1", "Delta 2", "Omicron 1"],
         plan=dict(completed=7, cancels=0, on_time=0.85, rating=4.4, price_ok=0.8, upheld=0, dismissed=0, open=0)),
    dict(key="worker6", first="Deepak", last="Chauhan", headline="AC technician – servicing, gas refill, installation",
         exp=8, base=600, verified=True, days="0,1,2,3,4,5,6", services=[("ac-repair", 600, PriceUnit.VISIT), ("appliance-repair", 400, PriceUnit.VISIT)],
         areas=["Gaur City", "Techzone 4", "Sector 16B", "Beta 2"],
         plan=dict(completed=10, cancels=1, on_time=0.8, rating=4.2, price_ok=0.75, upheld=1, dismissed=0, open=0)),
    dict(key="worker7", first="Sunita", last="Devi", headline="Home deep-cleaning specialist",
         exp=7, base=1200, verified=True, days="0,1,2,3,4,5", services=[("house-cleaning", 1200, PriceUnit.JOB)],
         areas=["Alpha 1", "Alpha 2", "Beta 1", "Gamma 1", "Gamma 2"],
         plan=dict(completed=14, cancels=0, on_time=0.95, rating=4.8, price_ok=1.0, upheld=0, dismissed=0, open=0)),
    dict(key="worker8", first="Rajesh", last="Pal", headline="Painter – interior, exterior and texture finishes",
         exp=12, base=900, verified=False, days="0,1,2,3,4,5", services=[("painting", 900, PriceUnit.JOB)],
         areas=["Omicron 1", "Omicron 3", "Mu 1", "Delta 2"],
         plan=dict(completed=5, cancels=0, on_time=0.6, rating=3.9, price_ok=0.6, upheld=0, dismissed=0, open=0)),
    dict(key="worker9", first="Farhan", last="Ali", headline="Pest control – cockroach, termite and mosquito treatment",
         exp=5, base=800, verified=True, days="0,1,2,3,4,5,6", services=[("pest-control", 800, PriceUnit.JOB)],
         areas=["Gaur City", "Techzone 4", "Alpha 1", "Knowledge Park III"],
         plan=dict(completed=4, cancels=0, on_time=1.0, rating=4.5, price_ok=1.0, upheld=0, dismissed=0, open=0)),
    dict(key="worker10", first="Neeraj", last="Gupta", headline="RO and appliance repair technician",
         exp=10, base=350, verified=True, days="0,1,2,3,4,5", services=[("ro-purifier", 350, PriceUnit.VISIT), ("appliance-repair", 450, PriceUnit.VISIT)],
         areas=["Delta 1", "Delta 2", "Gamma 2", "Pari Chowk"],
         plan=dict(completed=8, cancels=0, on_time=0.85, rating=4.3, price_ok=0.9, upheld=0, dismissed=1, open=0)),
    dict(key="worker11", first="Arjun", last="Singh", headline="Plumber – new to ServiSure, quick small repairs",
         exp=3, base=250, verified=False, pending_verification=True, days="0,1,2,3,4,5,6", services=[("plumbing", 250, PriceUnit.VISIT)],
         areas=["Alpha 1", "Beta 1"],
         plan=dict(completed=1, cancels=0, on_time=1.0, rating=5.0, price_ok=1.0, upheld=0, dismissed=0, open=0)),
    dict(key="worker12", first="Pooja", last="Rani", headline="House cleaning – kitchens and bathrooms",
         exp=2, base=900, verified=False, days="0,2,4,5,6", services=[("house-cleaning", 900, PriceUnit.JOB)],
         areas=["Gaur City", "Sector 16B"],
         plan=dict(completed=0, cancels=0, on_time=1.0, rating=4.0, price_ok=1.0, upheld=0, dismissed=0, open=0)),
    dict(key="worker13", first="Anil", last="Verma", headline="Electrician – switchboards and lighting",
         exp=4, base=200, verified=False, days="0,1,2,3,4,5", services=[("electrical", 200, PriceUnit.VISIT)],
         areas=["Alpha 2", "Beta 2", "Gamma 1"],
         plan=dict(completed=6, cancels=3, on_time=0.5, rating=3.3, price_ok=0.5, upheld=2, dismissed=0, open=0)),
]

BIO = ("{first} is a fictional service provider created for the ServiSure demonstration. "
       "Works across {areas} with {exp} years of experience. Arrives with own tools, explains the problem "
       "before starting and gives an estimate before any extra work.")

JOB_TEXT = {
    "plumbing": ["Kitchen tap leaking continuously", "Bathroom flush not working", "Replace wash basin pipe", "Water tank overflow valve broken"],
    "electrical": ["Ceiling fan making noise and slow", "Two switchboards sparking", "Install new light points in bedroom", "Inverter wiring check"],
    "ac-repair": ["Split AC not cooling, needs service", "AC gas refill before summer", "Window AC water leakage"],
    "carpentry": ["Wardrobe door hinge broken", "Repair dining chair legs", "Fix main door lock and latch"],
    "house-cleaning": ["Full 2BHK deep cleaning", "Kitchen and chimney deep clean", "Bathroom deep cleaning, two bathrooms"],
    "appliance-repair": ["Washing machine not spinning", "Refrigerator not cooling", "Geyser not heating"],
    "painting": ["Repaint one bedroom", "Touch-up of living room walls", "Balcony exterior paint"],
    "pest-control": ["Cockroach treatment for kitchen", "Termite treatment for wooden furniture", "Mosquito fogging"],
    "ro-purifier": ["RO filter change", "RO purifier leaking water", "Install new RO unit"],
}
GOOD_COMMENTS = [
    "Came on time, explained the problem clearly and fixed it neatly.",
    "Very professional and polite. Cleaned up after the work.",
    "Good work at the agreed price. Would book again.",
    "Quick diagnosis and a lasting fix. Recommended.",
    "Skilled and careful, finished the job in one visit.",
]
OK_COMMENTS = [
    "Work was fine but took longer than expected.",
    "Did the job, though arrived a little late.",
    "Decent work, charged slightly more than the estimate.",
]
BAD_COMMENTS = [
    "Arrived very late and the work had to be redone.",
    "Charged more than agreed and did not clean up.",
]


class Command(BaseCommand):
    help = "Create fictional ServiSure demonstration data for Greater Noida (repeatable)."

    def add_arguments(self, parser):
        parser.add_argument("--seed", type=int, default=2026, help="Random seed for repeatable data.")

    def handle(self, *args, **opts):
        self.rng = random.Random(opts["seed"])
        self.now = timezone.now()
        with transaction.atomic():
            self.clear()
            self.categories = self.make_categories()
            self.areas = self.make_areas()
            self.admin = self.make_admin()
            self.customers = self.make_customers()
            self.workers = self.make_workers()
            for spec in WORKERS:
                self.make_history(spec)
            self.make_open_bookings()
            for w in self.workers.values():
                if not w.trust_history.exists():
                    recalculate(w, trigger=Trigger.SEED, notify_worker=False)
            self.make_notifications()
        if opts.get("verbosity", 1) >= 1:
            self.report()

    # ------------------------------------------------------------------ reset
    def clear(self):
        demo_users = User.objects.filter(email__endswith=DEMO_DOMAIN)
        Booking.objects.filter(Q(is_demo=True) | Q(customer__in=demo_users) | Q(worker__user__in=demo_users)).delete()
        for w in WorkerProfile.objects.filter(user__in=demo_users):
            if w.id_document:
                w.id_document.delete(save=False)
            if w.photo:
                w.photo.delete(save=False)
        demo_users.delete()

    # ---------------------------------------------------------- reference data
    def make_categories(self):
        cats = {}
        for order, (name, slug, icon, desc) in enumerate(CATEGORIES):
            cat, _ = ServiceCategory.objects.update_or_create(
                slug=slug, defaults={"name": name, "icon": icon, "description": desc, "display_order": order, "is_active": True}
            )
            cats[slug] = cat
        return cats

    def make_areas(self):
        areas = {}
        for name, zone in AREAS:
            area, _ = ServiceArea.objects.update_or_create(name=name, defaults={"zone": zone, "city": "Greater Noida", "is_active": True})
            areas[name] = area
        return areas

    def make_admin(self):
        admin = User.objects.create_superuser(email="admin" + DEMO_DOMAIN, password=DEMO_PASSWORD,
                                              first_name="Demo", last_name="Administrator")
        admin.add_role(Role.ADMIN)
        return admin

    def make_customers(self):
        customers = {}
        for key, first, last, phone, area in CUSTOMERS:
            u = User.objects.create_user(email=key + DEMO_DOMAIN, password=DEMO_PASSWORD, first_name=first,
                                         last_name=last, phone=phone, locality=self.areas[area])
            u.add_role(Role.CUSTOMER)
            customers[key] = u
        return customers

    def make_workers(self):
        workers = {}
        for i, spec in enumerate(WORKERS, start=1):
            u = User.objects.create_user(email=spec["key"] + DEMO_DOMAIN, password=DEMO_PASSWORD, first_name=spec["first"],
                                         last_name=spec["last"], phone=f"98200000{i:02d}", locality=self.areas[spec["areas"][0]])
            u.add_role(Role.WORKER)
            status = VerificationStatus.VERIFIED if spec["verified"] else (
                VerificationStatus.PENDING if spec.get("pending_verification") else VerificationStatus.UNVERIFIED)
            w = WorkerProfile.objects.create(
                user=u, headline=spec["headline"], experience_years=spec["exp"], base_price=Decimal(spec["base"]),
                bio=BIO.format(first=spec["first"], areas=", ".join(spec["areas"][:3]), exp=spec["exp"]),
                working_days=spec["days"], verification_status=status, is_available=True, is_demo=True,
                verification_requested_at=self.now - timedelta(days=2) if status != VerificationStatus.UNVERIFIED else None,
            )
            for slug, price, unit in spec["services"]:
                WorkerService.objects.create(worker=w, category=self.categories[slug], price=Decimal(price), price_unit=unit)
            for name in spec["areas"]:
                WorkerServiceArea.objects.create(worker=w, area=self.areas[name])
            if status in (VerificationStatus.PENDING, VerificationStatus.VERIFIED):
                w.id_document.save(f"demo_document_{spec['key']}.png", ContentFile(self._demo_document(spec)), save=True)
            workers[spec["key"]] = w
        return workers

    def _demo_document(self, spec):
        """A placeholder image clearly marked as a fictional demonstration document."""
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (640, 360), "#eef7f7")
        d = ImageDraw.Draw(img)
        d.rectangle([10, 10, 630, 350], outline="#0e5e60", width=4)
        lines = ["FICTIONAL DEMONSTRATION DOCUMENT", "Not a real identity document",
                 f"Provider: {spec['first']} {spec['last']}", "ServiSure academic mini-project"]
        for i, line in enumerate(lines):
            d.text((40, 70 + i * 55), line, fill="#08383a")
        buf = BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    # ----------------------------------------------------------- history data
    def _customer_for(self, worker):
        zones = {a.zone for a in (link.area for link in worker.service_areas.select_related("area"))}
        local = [c for c in self.customers.values() if c.locality and c.locality.zone in zones]
        return self.rng.choice(local or list(self.customers.values()))

    def _area_for(self, worker, customer):
        areas = [link.area for link in worker.service_areas.select_related("area")]
        if customer.locality in areas:
            return customer.locality
        return self.rng.choice(areas)

    def _event(self, booking, src, dst, actor, when, note=""):
        e = BookingEvent.objects.create(booking=booking, from_status=src, to_status=dst, actor=actor, note=note)
        BookingEvent.objects.filter(pk=e.pk).update(created_at=when)

    def _rating(self, mean):
        r = round(self.rng.gauss(mean, 0.6))
        return max(1, min(5, r))

    def make_history(self, spec):
        worker = self.workers[spec["key"]]
        plan = spec["plan"]
        services = list(worker.services.select_related("category"))
        total = plan["completed"] + plan["cancels"]
        if total == 0:
            return
        # Spread past jobs over the last ~10 months, at least 4 days apart, oldest first.
        span = min(300, max(30, total * 18))
        offsets = sorted(self.rng.sample(range(5, span), total), reverse=True)
        offsets = [max(o, 5 + 4 * (total - i)) for i, o in enumerate(offsets)]
        kinds = ["completed"] * plan["completed"] + ["cancel"] * plan["cancels"]
        self.rng.shuffle(kinds)
        if kinds and kinds[-1] == "cancel" and plan["completed"]:
            kinds[-1], kinds[0] = kinds[0], kinds[-1]  # keep the most recent job a completed one
        complaint_queue = (["upheld"] * plan["upheld"] + ["dismissed"] * plan["dismissed"] + ["open"] * plan["open"])
        first_complaint_at = plan["completed"] - len(complaint_queue) + 1  # complaints go on the most recent jobs
        completed_bookings = []

        for kind, days_ago in zip(kinds, offsets):
            ws = self.rng.choice(services)
            customer = self._customer_for(worker)
            area = self._area_for(worker, customer)
            scheduled = (self.now - timedelta(days=days_ago)).replace(hour=self.rng.choice([9, 10, 11, 14, 16]), minute=0, second=0, microsecond=0)
            created = scheduled - timedelta(days=self.rng.randint(1, 3), hours=self.rng.randint(0, 6))
            accepted = created + timedelta(minutes=self.rng.randint(15, 240))
            b = Booking.objects.create(
                customer=customer, worker=worker, category=ws.category, area=area, is_demo=True,
                address=f"Fictional address, Tower {self.rng.randint(1, 20)}, {area.name}",
                description=self.rng.choice(JOB_TEXT[ws.category.slug]), scheduled_at=scheduled, quoted_price=ws.price,
            )
            self._event(b, "", S.PENDING, customer, created, "Booking requested")
            self._event(b, S.PENDING, S.ACCEPTED, worker.user, accepted)
            if kind == "cancel":
                closed = accepted + timedelta(hours=self.rng.randint(2, 20))
                reason = self.rng.choice(["Another urgent job came up", "Personal emergency", "Could not arrange parts"])
                Booking.objects.filter(pk=b.pk).update(status=S.CANCELLED, cancelled_by=Side.WORKER, cancel_reason=reason,
                                                       created_at=created, accepted_at=accepted, closed_at=closed)
                self._event(b, S.ACCEPTED, S.CANCELLED, worker.user, closed, reason)
                continue
            on_time = self.rng.random() < plan["on_time"]
            started = scheduled + timedelta(minutes=self.rng.randint(-10, 20) if on_time else self.rng.randint(45, 150))
            completed = started + timedelta(minutes=self.rng.randint(45, 200))
            price_ok = self.rng.random() < plan["price_ok"]
            factor = self.rng.choice([1.0, 1.0, 1.05, 0.95]) if price_ok else self.rng.choice([1.25, 1.3, 1.4, 1.6])
            final = (ws.price * Decimal(str(factor))).quantize(Decimal("1"))
            Booking.objects.filter(pk=b.pk).update(status=S.COMPLETED, created_at=created, accepted_at=accepted,
                                                   started_at=started, completed_at=completed, final_price=final)
            self._event(b, S.ACCEPTED, S.IN_PROGRESS, worker.user, started)
            self._event(b, S.IN_PROGRESS, S.COMPLETED, worker.user, completed)
            b.refresh_from_db()
            completed_bookings.append(b)

            if self.rng.random() < 0.8:
                rating = self._rating(plan["rating"] - (0.4 if not on_time else 0) - (0.4 if not price_ok else 0))
                comment = self.rng.choice(GOOD_COMMENTS if rating >= 4 else OK_COMMENTS if rating == 3 else BAD_COMMENTS)
                r = Review.objects.create(booking=b, customer=customer, worker=worker, rating=rating, comment=comment,
                                          arrived_on_time=on_time, price_as_agreed=price_ok)
                Review.objects.filter(pk=r.pk).update(created_at=completed + timedelta(hours=self.rng.randint(2, 30)))

            # Complaints are attached to the most recent jobs.
            if complaint_queue and len(completed_bookings) >= first_complaint_at:
                outcome = complaint_queue.pop(0)
                self._complaint(b, outcome, completed)

            row = recalculate(worker, trigger=Trigger.SEED, notify_worker=False)
            TrustScoreHistory.objects.filter(pk=row.pk).update(created_at=completed + timedelta(hours=1))

    def _complaint(self, booking, outcome, when):
        kind = self.rng.choice([ComplaintType.LATE_ARRIVAL, ComplaintType.OVERCHARGING, ComplaintType.POOR_QUALITY])
        texts = {
            ComplaintType.LATE_ARRIVAL: "The provider arrived much later than the agreed time without informing me.",
            ComplaintType.OVERCHARGING: "The final amount was noticeably higher than the price agreed before the work.",
            ComplaintType.POOR_QUALITY: "The repair stopped working within two days and the provider did not respond.",
        }
        status = {"upheld": ComplaintStatus.UPHELD, "dismissed": ComplaintStatus.DISMISSED, "open": ComplaintStatus.OPEN}[outcome]
        resolved = status != ComplaintStatus.OPEN
        notes = {
            "upheld": "Fictional demo: customer's account matched the booking timestamps; complaint upheld.",
            "dismissed": "Fictional demo: booking records showed the job was on time and at the quoted price; dismissed.",
            "open": "",
        }[outcome]
        c = Complaint.objects.create(booking=booking, raised_by=booking.customer, complaint_type=kind, description=texts[kind],
                                     status=status, admin_notes=notes, is_demo=True,
                                     resolved_by=self.admin if resolved else None,
                                     resolved_at=when + timedelta(days=2) if resolved else None)
        Complaint.objects.filter(pk=c.pk).update(created_at=when + timedelta(hours=6))

    # ----------------------------------------------------------- current data
    def _open_booking(self, worker_key, customer_key, status, days_ahead, hour=11):
        worker = self.workers[worker_key]
        customer = self.customers[customer_key]
        ws = worker.services.select_related("category").first()
        area = self._area_for(worker, customer)
        scheduled = (self.now + timedelta(days=days_ahead)).replace(hour=hour, minute=0, second=0, microsecond=0)
        created = self.now - timedelta(hours=self.rng.randint(2, 20))
        b = Booking.objects.create(customer=customer, worker=worker, category=ws.category, area=area, is_demo=True,
                                   address=f"Fictional address, Tower {self.rng.randint(1, 20)}, {area.name}",
                                   description=self.rng.choice(JOB_TEXT[ws.category.slug]), scheduled_at=scheduled,
                                   quoted_price=ws.price)
        self._event(b, "", S.PENDING, customer, created, "Booking requested")
        fields = {"created_at": created}
        if status in (S.ACCEPTED, S.IN_PROGRESS):
            fields["accepted_at"] = created + timedelta(hours=1)
            self._event(b, S.PENDING, S.ACCEPTED, worker.user, fields["accepted_at"])
        if status == S.IN_PROGRESS:
            fields["started_at"] = self.now - timedelta(minutes=40)
            self._event(b, S.ACCEPTED, S.IN_PROGRESS, worker.user, fields["started_at"])
        if status in (S.REJECTED, S.CANCELLED):
            fields["closed_at"] = created + timedelta(hours=2)
            if status == S.CANCELLED:
                fields["cancelled_by"] = Side.CUSTOMER
                fields["cancel_reason"] = "Problem fixed itself"
                self._event(b, S.PENDING, S.CANCELLED, customer, fields["closed_at"], "Problem fixed itself")
            else:
                fields["cancel_reason"] = "Fully booked on that day"
                self._event(b, S.PENDING, S.REJECTED, worker.user, fields["closed_at"], "Fully booked on that day")
        Booking.objects.filter(pk=b.pk).update(status=status, **fields)
        return b

    def make_open_bookings(self):
        self._open_booking("worker1", "customer2", S.PENDING, 2)
        self._open_booking("worker3", "customer1", S.ACCEPTED, 3)
        self._open_booking("worker6", "customer4", S.IN_PROGRESS, 0, hour=max(0, timezone.localtime(self.now).hour))
        self._open_booking("worker7", "customer3", S.PENDING, 4, hour=10)
        self._open_booking("worker2", "customer5", S.ACCEPTED, 1, hour=17)
        self._open_booking("worker5", "customer1", S.REJECTED, 5)
        self._open_booking("worker10", "customer5", S.CANCELLED, 6)
        self._open_booking("worker4", "customer6", S.PENDING, 2, hour=15)
        # A recent completed job of customer1 that still awaits a review.
        worker = self.workers["worker5"]
        ws = worker.services.first()
        when = self.now - timedelta(days=2)
        b = Booking.objects.create(customer=self.customers["customer1"], worker=worker, category=ws.category,
                                   area=self.areas["Alpha 1"], is_demo=True, address="Fictional address, Tower 7, Alpha 1",
                                   description="Wardrobe door hinge broken", scheduled_at=when, quoted_price=ws.price)
        Booking.objects.filter(pk=b.pk).update(status=S.COMPLETED, created_at=when - timedelta(days=1),
                                               accepted_at=when - timedelta(hours=20), started_at=when + timedelta(minutes=5),
                                               completed_at=when + timedelta(hours=2), final_price=ws.price)
        self._event(b, "", S.PENDING, b.customer, when - timedelta(days=1), "Booking requested")
        self._event(b, S.PENDING, S.ACCEPTED, worker.user, when - timedelta(hours=20))
        self._event(b, S.ACCEPTED, S.IN_PROGRESS, worker.user, when + timedelta(minutes=5))
        self._event(b, S.IN_PROGRESS, S.COMPLETED, worker.user, when + timedelta(hours=2))
        row = recalculate(worker, trigger=Trigger.SEED, notify_worker=False)
        TrustScoreHistory.objects.filter(pk=row.pk).update(created_at=when + timedelta(hours=3))

    def make_notifications(self):
        c1 = self.customers["customer1"]
        Notification.objects.create(user=c1, message="Welcome to ServiSure! This is fictional demonstration data.", link="/dashboard/")
        Notification.objects.create(user=c1, message="Your booking with Manoj Vishwakarma is completed. Please rate your experience.",
                                    link="/bookings/")
        w1 = self.workers["worker1"].user
        Notification.objects.create(user=w1, message="New booking request from Rohit Mehra for Plumbing.", link="/bookings/requests/")
        Notification.objects.create(user=self.admin, message="Arjun Singh has requested profile verification.",
                                    link="/admin-dashboard/#verification")

    def report(self):
        self.stdout.write(self.style.SUCCESS("Fictional ServiSure demonstration data created."))
        self.stdout.write(f"  Categories: {ServiceCategory.objects.count()}   Localities: {ServiceArea.objects.count()}")
        self.stdout.write(f"  Customers: {len(self.customers)}   Workers: {len(self.workers)}   "
                          f"Bookings: {Booking.objects.filter(is_demo=True).count()}   Reviews: {Review.objects.filter(booking__is_demo=True).count()}   "
                          f"Complaints: {Complaint.objects.filter(is_demo=True).count()}")
        for w in WorkerProfile.objects.filter(is_demo=True).select_related("user").order_by("user__email"):
            score = w.trust_score if w.trust_score is not None else f"Not Enough Data Yet ({w.completed_jobs} of 3)"
            self.stdout.write(f"  {w.user.email:<28} {w.display_name:<22} Trust Score: {score}")
        self.stdout.write("")
        self.stdout.write(f"Demo accounts (password for all: {DEMO_PASSWORD}):")
        self.stdout.write(f"  Administrator  admin{DEMO_DOMAIN}")
        self.stdout.write(f"  Customer       customer1{DEMO_DOMAIN} ... customer{len(CUSTOMERS)}{DEMO_DOMAIN}")
        self.stdout.write(f"  Provider       worker1{DEMO_DOMAIN} (plumber, Alpha 1) ... worker{len(WORKERS)}{DEMO_DOMAIN}")
