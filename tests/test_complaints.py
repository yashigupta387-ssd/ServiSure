"""Complaints and their effect on the Trust Score (report test cases TC-36 and TC-37)."""
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Notification
from apps.bookings.models import BookingStatus
from apps.complaints.models import Complaint, ComplaintStatus
from apps.complaints.services import ComplaintError, update_status
from apps.trust_engine.models import TrustScoreHistory
from apps.trust_engine.services import recalculate

from .factories import (
    make_admin, make_area, make_booking, make_category, make_completed_bookings, make_complaint, make_customer,
    make_worker,
)


class ComplaintTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plumbing = make_category("Plumbing", "plumbing")
        cls.alpha1 = make_area("Alpha 1", zone="Alpha")
        cls.customer = make_customer()
        cls.admin = make_admin()
        cls.worker = make_worker(categories=[cls.plumbing], areas=[cls.alpha1])

    def test_customer_files_complaint(self):
        """TC-36: A customer files a complaint on an accepted booking: it is Open and visible to staff."""
        booking = make_booking(self.customer, self.worker, status=BookingStatus.ACCEPTED)
        self.client.force_login(self.customer)
        response = self.client.post(reverse("complaints:create", args=[booking.pk]), {
            "complaint_type": "late_arrival",
            "description": "The provider arrived two hours late and did not call.",
        })
        complaint = Complaint.objects.get(booking=booking)
        self.assertRedirects(response, reverse("complaints:detail", args=[complaint.pk]), fetch_redirect_response=False)
        self.assertEqual(complaint.status, ComplaintStatus.OPEN)
        self.assertEqual(complaint.raised_by, self.customer)
        self.assertTrue(Notification.objects.filter(user=self.admin, message__contains=f"#{complaint.pk}").exists())

        self.client.force_login(self.admin)
        response = self.client.get(reverse("dashboard:admin_complaints"))
        self.assertEqual(response.status_code, 200)
        self.assertIn(complaint, list(response.context["complaints"]))
        # Not visible to the worker it is about.
        self.client.force_login(self.worker.user)
        self.assertEqual(self.client.get(reverse("complaints:detail", args=[complaint.pk])).status_code, 404)

    def test_complaint_on_pending_booking_refused(self):
        """TC-36b: A complaint cannot be raised on a booking the provider never accepted."""
        booking = make_booking(self.customer, self.worker)
        self.client.force_login(self.customer)
        response = self.client.post(reverse("complaints:create", args=[booking.pk]), {
            "complaint_type": "no_show", "description": "Nobody came at all on the scheduled day."})
        self.assertRedirects(response, booking.get_absolute_url(), fetch_redirect_response=False)
        self.assertFalse(Complaint.objects.exists())

    def test_admin_upholds_complaint(self):
        """TC-37: An administrator upholds a complaint: the worker is notified and the Trust Score is recalculated."""
        bookings = make_completed_bookings(self.worker, self.customer, 4)
        recalculate(self.worker)
        self.worker.refresh_from_db()
        before = self.worker.trust_score
        complaint = make_complaint(bookings[0])

        with self.captureOnCommitCallbacks(execute=True):
            update_status(complaint.pk, ComplaintStatus.UPHELD, self.admin, notes="Confirmed with both parties.")
        complaint.refresh_from_db()
        self.assertEqual(complaint.status, ComplaintStatus.UPHELD)
        self.assertEqual(complaint.resolved_by, self.admin)
        self.assertTrue(Notification.objects.filter(user=self.worker.user, message__contains="upheld").exists())
        row = TrustScoreHistory.objects.filter(worker=self.worker).first()
        self.assertEqual(row.trigger, "complaint")
        self.assertLess(row.complaint, 100)
        self.worker.refresh_from_db()
        self.assertLess(self.worker.trust_score, before)

    def test_invalid_complaint_transition(self):
        """TC-37b: A dismissed complaint cannot be moved straight to Upheld."""
        booking = make_completed_bookings(self.worker, self.customer, 1)[0]
        complaint = make_complaint(booking, status=ComplaintStatus.DISMISSED)
        with self.assertRaises(ComplaintError):
            update_status(complaint.pk, ComplaintStatus.UPHELD, self.admin)
