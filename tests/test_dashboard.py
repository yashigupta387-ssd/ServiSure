"""Dashboards, suspicious-activity flags, verification decisions and public page smoke tests."""
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.bookings.models import BookingStatus
from apps.complaints.models import ComplaintStatus
from apps.dashboard.flags import collect_flags
from apps.workers.models import VerificationStatus

from .factories import (make_admin, make_area, make_booking, make_category, make_complaint, make_completed_bookings,
                        make_customer, make_worker, make_worker_cancelled)


class DashboardBase(TestCase):
    def setUp(self):
        self.cat = make_category("Plumbing", "plumbing")
        self.area = make_area("Alpha 1", zone="Alpha–Beta")
        self.customer = make_customer()
        self.worker = make_worker(categories=[self.cat], areas=[self.area], first_name="Ramesh")
        self.admin = make_admin()


class AdminDashboardTests(DashboardBase):
    def test_admin_dashboard_access(self):
        """TC-40: The administrator dashboard renders totals and charts for staff and returns 403 to a customer."""
        make_completed_bookings(self.worker, self.customer, 2)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("dashboard:admin")).status_code, 403)
        self.client.force_login(self.admin)
        r = self.client.get(reverse("dashboard:admin"))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["totals"]["completed"], 2)
        self.assertIn("charts_json", r.context)

    def test_verification_decision(self):
        """TC-41: An administrator approves a pending verification request; the worker becomes Verified and is notified."""
        self.worker.verification_status = VerificationStatus.PENDING
        self.worker.save()
        self.client.force_login(self.admin)
        r = self.client.post(reverse("dashboard:verification_decision", args=[self.worker.pk]), {"decision": "approve"})
        self.assertRedirects(r, reverse("dashboard:admin"))
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.verification_status, VerificationStatus.VERIFIED)
        self.assertTrue(self.worker.user.notifications.filter(message__icontains="verified").exists())

    def test_admin_resolves_complaint_from_dashboard(self):
        """TC-42: Resolving a complaint through the admin dashboard form marks it Upheld and records the administrator."""
        booking = make_booking(self.customer, self.worker, status=BookingStatus.COMPLETED)
        complaint = make_complaint(booking)
        self.client.force_login(self.admin)
        with self.captureOnCommitCallbacks(execute=True):
            r = self.client.post(reverse("dashboard:admin_complaint", args=[complaint.pk]),
                                 {"status": ComplaintStatus.UPHELD, "notes": "Timestamps confirm late arrival."})
        self.assertRedirects(r, reverse("dashboard:admin"))
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, ComplaintStatus.UPHELD)
        self.assertEqual(complaint.resolved_by, self.admin)


class FlagTests(DashboardBase):
    def test_review_farming_flag(self):
        """TC-43: Three completed bookings of the same customer-worker pair within 7 days raise a review-farming flag."""
        make_completed_bookings(self.worker, self.customer, 3)
        rules = [f["rule"] for f in collect_flags()]
        self.assertIn("Possible review farming", rules)

    def test_cancellation_and_complaint_flags(self):
        """TC-44: High worker cancellation rate and repeated upheld complaints are flagged; a clean worker is not."""
        done = make_completed_bookings(self.worker, self.customer, 3,
                                       scheduled_at=timezone.now() - timedelta(days=20))
        for _ in range(3):
            make_worker_cancelled(self.customer, self.worker)
        for b in done[:2]:
            make_complaint(b, status=ComplaintStatus.UPHELD, resolved_at=timezone.now() - timedelta(days=1))
        clean = make_worker(categories=[self.cat], areas=[self.area], first_name="Clean")
        make_booking(self.customer, clean, status=BookingStatus.COMPLETED)
        flags = collect_flags()
        rules = {f["rule"] for f in flags}
        self.assertIn("High cancellation rate", rules)
        self.assertIn("Repeated upheld complaints", rules)
        self.assertFalse(any("Clean" in f["detail"] for f in flags))


class PublicPageTests(DashboardBase):
    def test_public_pages_and_api(self):
        """TC-45: Public pages and read-only JSON endpoints respond 200 and never expose private fields."""
        for name in ["dashboard:landing", "dashboard:trust_explained", "services:categories", "workers:search",
                     "api:categories", "api:areas", "api:workers", "api:recommendations"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        r = self.client.get(reverse("api:worker_trust", args=[self.worker.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "not_enough_data")
        body = self.client.get(reverse("api:workers")).content.decode()
        self.assertNotIn(self.worker.user.email, body)
        self.assertNotIn("phone", body)

    def test_worker_dashboard_and_availability(self):
        """TC-46: The worker dashboard shows profile completion and the availability toggle switches the worker off."""
        self.client.force_login(self.worker.user)
        r = self.client.get(reverse("dashboard:worker"))
        self.assertEqual(r.status_code, 200)
        self.assertIn("completion", r.context)
        self.client.post(reverse("dashboard:toggle_availability"))
        self.worker.refresh_from_db()
        self.assertFalse(self.worker.is_available)
