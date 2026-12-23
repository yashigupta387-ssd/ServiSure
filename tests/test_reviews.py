"""Verified reviews (report test cases TC-24 to TC-27)."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.bookings.models import BookingStatus
from apps.reviews.forms import ReviewForm
from apps.reviews.models import Review
from apps.reviews.services import ReviewError, submit_review
from apps.trust_engine.models import TrustScoreHistory
from apps.trust_engine.services import recalculate

from .factories import make_area, make_booking, make_category, make_completed_bookings, make_customer, make_worker

REVIEW = {"rating": "5", "comment": "Fixed the leak quickly and cleaned up afterwards.",
          "arrived_on_time": "True", "price_as_agreed": "True"}


class ReviewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plumbing = make_category("Plumbing", "plumbing")
        cls.alpha1 = make_area("Alpha 1", zone="Alpha")
        cls.customer = make_customer()
        cls.worker = make_worker(categories=[cls.plumbing], areas=[cls.alpha1])

    def test_review_updates_worker_and_score(self):
        """TC-24: Reviewing a completed booking saves the review and updates the worker's average, count and Trust Score."""
        bookings = make_completed_bookings(self.worker, self.customer, 3)
        recalculate(self.worker)
        self.worker.refresh_from_db()
        score_before = self.worker.trust_score
        self.assertIsNotNone(score_before)
        self.assertEqual(self.worker.review_count, 0)

        self.client.force_login(self.customer)
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            response = self.client.post(reverse("reviews:create", args=[bookings[0].pk]), {**REVIEW, "rating": "4"})
        self.assertEqual(len(callbacks), 1)
        self.assertRedirects(response, self.worker.get_absolute_url(), fetch_redirect_response=False)

        review = Review.objects.get(booking=bookings[0])
        self.assertEqual((review.rating, review.customer, review.worker), (4, self.customer, self.worker))
        self.worker.refresh_from_db()
        self.assertEqual(self.worker.review_count, 1)
        self.assertEqual(self.worker.avg_rating, Decimal("4.00"))
        latest = TrustScoreHistory.objects.filter(worker=self.worker).first()
        self.assertEqual(latest.trigger, "review")
        self.assertIsNotNone(latest.feedback)
        self.assertEqual(self.worker.trust_score, latest.score)
        self.assertNotEqual(self.worker.trust_score, score_before)

    def test_review_in_progress_refused(self):
        """TC-25: A review of a booking that is still In Progress is refused."""
        booking = make_booking(self.customer, self.worker, status=BookingStatus.IN_PROGRESS)
        with self.assertRaisesMessage(ReviewError, "only after the job is completed"):
            submit_review(booking, self.customer, rating=5, comment="Great work done here.",
                          arrived_on_time=True, price_as_agreed=True)
        self.client.force_login(self.customer)
        response = self.client.post(reverse("reviews:create", args=[booking.pk]), REVIEW)
        self.assertRedirects(response, booking.get_absolute_url(), fetch_redirect_response=False)
        self.assertFalse(Review.objects.exists())

    def test_second_review_refused(self):
        """TC-26: A second review of the same booking is refused and only one review row exists."""
        booking = make_completed_bookings(self.worker, self.customer, 1)[0]
        self.client.force_login(self.customer)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("reviews:create", args=[booking.pk]), REVIEW)
        self.assertEqual(Review.objects.filter(booking=booking).count(), 1)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("reviews:create", args=[booking.pk]), {**REVIEW, "rating": "1"})
        self.assertRedirects(response, booking.get_absolute_url(), fetch_redirect_response=False)
        with self.assertRaisesMessage(ReviewError, "already reviewed"):
            submit_review(booking, self.customer, rating=1, comment="Trying to review twice.",
                          arrived_on_time=True, price_as_agreed=True)
        self.assertEqual(Review.objects.filter(booking=booking).count(), 1)
        self.assertEqual(Review.objects.get(booking=booking).rating, 5)

    def test_rating_out_of_range(self):
        """TC-27: A rating of 6 fails validation in the form and in the model."""
        form = ReviewForm(data={**REVIEW, "rating": "6"})
        self.assertFalse(form.is_valid())
        self.assertIn("rating", form.errors)

        booking = make_completed_bookings(self.worker, self.customer, 1)[0]
        review = Review(booking=booking, customer=self.customer, worker=self.worker, rating=6,
                        comment="Out of range rating test.", arrived_on_time=True, price_as_agreed=True)
        with self.assertRaises(ValidationError) as ctx:
            review.full_clean()
        self.assertIn("rating", ctx.exception.message_dict)
        self.assertFalse(Review.objects.exists())
