"""End-to-end acceptance scenario (report test case TC-39) and the demo seeding command."""
import unittest
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import Notification
from apps.bookings.models import Booking, BookingStatus
from apps.reviews.models import Review
from apps.trust_engine.services import recalculate
from apps.workers.models import WorkerProfile

from .factories import (
    PASSWORD, booking_post_data, make_area, make_category, make_completed_bookings, make_customer, make_review, make_worker,
)

SEED_COMMAND = Path(settings.BASE_DIR) / "apps" / "dashboard" / "management" / "commands" / "seed_demo.py"


class AcceptanceScenarioTests(TestCase):
    def test_full_booking_journey(self):
        """TC-39: Customer finds a plumber in Alpha 1, books, the worker accepts/starts/completes, the customer reviews and the score updates."""
        plumbing = make_category("Plumbing", "plumbing")
        alpha1 = make_area("Alpha 1", zone="Alpha")
        customer = make_customer(email="asha@example.com", first_name="Asha", locality=alpha1)
        worker = make_worker(categories=[plumbing], areas=[alpha1], first_name="Ramesh", last_name="Kumar",
                             headline="Plumber – leak repair and bathroom fittings")
        worker.user.email = "ramesh@example.com"
        worker.user.save()
        # Track record before the scenario: 3 completed jobs, one of them reviewed with 3 stars.
        history = make_completed_bookings(worker, make_customer(), 3)
        make_review(history[0], rating=3)
        recalculate(worker)
        worker.refresh_from_db()
        score_before, reviews_before = worker.trust_score, worker.review_count
        self.assertIsNotNone(score_before)
        self.assertEqual(reviews_before, 1)

        # 1. Customer logs in with email and password.
        response = self.client.post(reverse("accounts:login"), {"username": "asha@example.com", "password": PASSWORD})
        self.assertRedirects(response, reverse("accounts:home"), fetch_redirect_response=False)

        # 2. Searches for a plumber in Alpha 1 and sees the worker.
        response = self.client.get(reverse("workers:search"), {"category": "plumbing", "area": alpha1.pk})
        self.assertEqual(response.status_code, 200)
        self.assertIn(worker.pk, [rec.worker.pk for rec in response.context["page"]])
        self.assertContains(response, "Ramesh")

        # 3. Opens the profile: the Trust Score is shown.
        response = self.client.get(reverse("workers:profile", args=[worker.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_book"])
        self.assertEqual(response.context["trust"]["score"], score_before)
        self.assertContains(response, str(score_before))

        # 4. Books the worker.
        response = self.client.post(reverse("bookings:create", args=[worker.pk]),
                                    booking_post_data(plumbing, alpha1, address="Flat 7, Tower B, Test Society"))
        booking = Booking.objects.get(customer=customer)
        self.assertRedirects(response, booking.get_absolute_url(), fetch_redirect_response=False)
        self.assertEqual(booking.status, BookingStatus.PENDING)
        self.client.logout()

        # 5. Worker logs in and moves the booking Accepted -> In Progress -> Completed.
        response = self.client.post(reverse("accounts:login"), {"username": "ramesh@example.com", "password": PASSWORD})
        self.assertRedirects(response, reverse("accounts:home"), fetch_redirect_response=False)
        change = reverse("bookings:change", args=[booking.pk])
        self.client.post(change, {"new_status": BookingStatus.ACCEPTED})
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.ACCEPTED)
        self.client.post(change, {"new_status": BookingStatus.IN_PROGRESS})
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.IN_PROGRESS)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(change, {"new_status": BookingStatus.COMPLETED, "final_price": str(booking.quoted_price)})
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.COMPLETED)
        self.assertEqual(booking.final_price, booking.quoted_price)
        self.assertTrue(Notification.objects.filter(user=customer, message__contains="Please rate").exists())
        self.client.logout()

        # 6. Customer submits a 5-star review.
        self.client.post(reverse("accounts:login"), {"username": "asha@example.com", "password": PASSWORD})
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("reviews:create", args=[booking.pk]), {
                "rating": "5", "comment": "Excellent work, fixed the leak and cleaned up.",
                "arrived_on_time": "True", "price_as_agreed": "True",
            })
        self.assertRedirects(response, worker.get_absolute_url(), fetch_redirect_response=False)
        self.assertTrue(Review.objects.filter(booking=booking, rating=5).exists())

        worker = WorkerProfile.objects.get(pk=worker.pk)
        self.assertEqual(worker.review_count, reviews_before + 1)
        self.assertEqual(worker.completed_jobs, 4)
        self.assertIsNotNone(worker.trust_score)
        self.assertNotEqual(worker.trust_score, score_before)

        # 7. The public profile shows the new score and review.
        response = self.client.get(reverse("workers:profile", args=[worker.pk]))
        self.assertEqual(response.context["trust"]["score"], worker.trust_score)
        self.assertContains(response, str(worker.trust_score))
        self.assertContains(response, "Excellent work, fixed the leak")
        self.client.logout()

        # 8. The worker dashboard shows the updated score and review count.
        self.client.force_login(worker.user)
        response = self.client.get(reverse("dashboard:worker"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["trust"]["score"], worker.trust_score)
        self.assertEqual(response.context["worker"].review_count, reviews_before + 1)
        self.assertContains(response, str(worker.trust_score))


@unittest.skipUnless(SEED_COMMAND.exists(), "seed_demo command not written yet")
class SeedDemoTests(TestCase):
    def test_seed_demo_runs(self):
        """TC-EX-08: python manage.py seed_demo runs and creates listed demo workers with Trust Scores."""
        call_command("seed_demo", verbosity=0)
        self.assertTrue(WorkerProfile.objects.listed().exists())
        self.assertTrue(WorkerProfile.objects.filter(trust_score__isnull=False).exists())
        self.assertTrue(Booking.objects.filter(status=BookingStatus.COMPLETED).exists())
