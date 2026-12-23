"""Security checks (report test case TC-38 plus a few related checks)."""
from django.test import Client, TestCase
from django.urls import reverse

from apps.bookings.models import Booking, BookingStatus

from .factories import booking_post_data, make_area, make_booking, make_category, make_customer, make_worker


class SecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plumbing = make_category("Plumbing", "plumbing")
        cls.alpha1 = make_area("Alpha 1", zone="Alpha")
        cls.customer = make_customer()
        cls.worker = make_worker(categories=[cls.plumbing], areas=[cls.alpha1])

    def test_booking_without_csrf_token(self):
        """TC-38: POSTing the booking form without a CSRF token is rejected with 403 and nothing is saved."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.customer)
        response = client.post(reverse("bookings:create", args=[self.worker.pk]),
                               booking_post_data(self.plumbing, self.alpha1))
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Booking.objects.exists())

    def test_status_change_without_csrf_token(self):
        """TC-38b: A status change POST without a CSRF token is rejected with 403."""
        booking = make_booking(self.customer, self.worker)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.worker.user)
        response = client.post(reverse("bookings:change", args=[booking.pk]), {"new_status": "accepted"})
        self.assertEqual(response.status_code, 403)
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.PENDING)

    def test_verification_document_admin_only(self):
        """TC-SEC-01: A worker's private verification document cannot be fetched by non-administrators."""
        url = reverse("workers:document", args=[self.worker.pk])
        self.client.force_login(self.worker.user)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_status_change_ignores_external_next(self):
        """TC-SEC-02: The status change view does not redirect to an external "next" URL (no open redirect)."""
        booking = make_booking(self.customer, self.worker)
        self.client.force_login(self.worker.user)
        response = self.client.post(reverse("bookings:change", args=[booking.pk]),
                                    {"new_status": "accepted", "next": "//evil.example.com/"})
        self.assertRedirects(response, booking.get_absolute_url(), fetch_redirect_response=False)

    def test_get_not_allowed_for_state_change(self):
        """TC-SEC-03: State-changing endpoints refuse GET requests (405)."""
        booking = make_booking(self.customer, self.worker)
        self.client.force_login(self.worker.user)
        self.assertEqual(self.client.get(reverse("bookings:change", args=[booking.pk])).status_code, 405)
        self.assertEqual(self.client.get(reverse("accounts:add_role", args=["worker"])).status_code, 405)
