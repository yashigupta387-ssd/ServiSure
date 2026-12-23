"""Roles and access control (report test cases TC-06 to TC-09)."""
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Role
from apps.workers.models import WorkerProfile

from .factories import make_area, make_booking, make_category, make_customer, make_worker


class RoleTests(TestCase):
    def test_customer_adds_worker_role(self):
        """TC-06: A customer adds the Worker role: same user id holds both roles, a WorkerProfile exists and the view can be switched."""
        user = make_customer()
        user_id = user.pk
        self.client.force_login(user)

        response = self.client.post(reverse("accounts:add_role", args=[Role.WORKER]))
        self.assertRedirects(response, reverse("workers:edit_profile"), fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertEqual(user.pk, user_id)
        self.assertEqual(set(user.roles.values_list("role", flat=True)), {Role.CUSTOMER, Role.WORKER})
        self.assertTrue(WorkerProfile.objects.filter(user_id=user_id).exists())

        response = self.client.post(reverse("accounts:switch_view", args=[Role.CUSTOMER]))
        self.assertRedirects(response, reverse("accounts:home"), fetch_redirect_response=False)
        self.assertEqual(self.client.session["active_view"], Role.CUSTOMER)
        self.assertRedirects(self.client.get(reverse("accounts:home")), reverse("dashboard:customer"),
                             fetch_redirect_response=False)

        self.client.post(reverse("accounts:switch_view", args=[Role.WORKER]))
        self.assertEqual(self.client.session["active_view"], Role.WORKER)
        self.assertRedirects(self.client.get(reverse("accounts:home")), reverse("dashboard:worker"),
                             fetch_redirect_response=False)

    def test_switch_to_role_not_held_is_refused(self):
        """TC-06b: Switching to a role the user does not hold is refused (404)."""
        self.client.force_login(make_customer())
        response = self.client.post(reverse("accounts:switch_view", args=[Role.WORKER]))
        self.assertEqual(response.status_code, 404)


class AccessControlTests(TestCase):
    def test_customer_cannot_open_worker_dashboard(self):
        """TC-07: A customer requesting /worker/ receives 403 Forbidden."""
        self.client.force_login(make_customer())
        response = self.client.get("/worker/")
        self.assertEqual(response.status_code, 403)

    def test_anonymous_redirected_to_login(self):
        """TC-08: An anonymous visitor requesting /bookings/ is redirected to the login page."""
        response = self.client.get("/bookings/")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("accounts:login")))
        self.assertIn("next=/bookings/", response["Location"])

    def test_other_users_booking_is_404(self):
        """TC-09: Opening another user's booking id returns 404 (no data leak)."""
        cat, area = make_category("Plumbing", "plumbing"), make_area("Alpha 1")
        worker = make_worker(categories=[cat], areas=[area])
        booking = make_booking(make_customer(), worker)
        self.client.force_login(make_customer())
        self.assertEqual(self.client.get(reverse("bookings:detail", args=[booking.pk])).status_code, 404)
        response = self.client.post(reverse("bookings:change", args=[booking.pk]), {"new_status": "cancelled"})
        self.assertEqual(response.status_code, 404)
