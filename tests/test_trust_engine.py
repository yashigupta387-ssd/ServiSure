"""Trust Score calculator and engine (report test cases TC-28 to TC-32, plus calculator edge cases)."""
from decimal import Decimal

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from apps.bookings.models import BookingStatus
from apps.bookings.transitions import change_status
from apps.complaints.models import ComplaintStatus
from apps.trust_engine import calculator as calc
from apps.trust_engine.calculator import Evidence, calculate, price_consistency
from apps.trust_engine.models import TrustScoreHistory
from apps.trust_engine.services import breakdown, recalculate

from .factories import (
    make_area, make_booking, make_category, make_completed_bookings, make_complaint, make_customer, make_worker,
)


class CalculatorTests(SimpleTestCase):
    def test_worked_example(self):
        """TC-29: The report's worked example gives Trust Score 81.5 with medium confidence and the expected components."""
        ev = Evidence(completed=8, accepted=9, worker_cancelled_after_accept=1, on_time=7, ratings=[5, 4, 5, 4, 5, 3],
                      upheld_complaints=1, prices=[(1000, 1000)] * 7 + [(1000, 1300)])
        result = calculate(ev)
        self.assertEqual(result.score, 81.5)
        self.assertEqual(result.confidence, "medium")
        expected = {"completion": 88.9, "punctuality": 87.5, "feedback": 76.4, "complaint": 62.5,
                    "cancellation": 77.8, "pricing": 93.8}
        for key, value in expected.items():
            self.assertAlmostEqual(result.components[key], value, places=1, msg=key)
        self.assertAlmostEqual(sum(result.weights_used.values()), 1.0, places=3)

    def test_no_reviews_rescales_weights(self):
        """TC-30: 5 completed jobs and no reviews: feedback is None and the remaining weights sum to 1."""
        result = calculate(Evidence(completed=5, accepted=5, on_time=5, prices=[(500, 500)] * 5))
        self.assertIsNone(result.components["feedback"])
        self.assertNotIn("feedback", result.weights_used)
        self.assertAlmostEqual(sum(result.weights_used.values()), 1.0, places=3)
        self.assertAlmostEqual(result.weights_used["completion"], 0.25 / 0.80, places=3)
        self.assertEqual(result.score, 100.0)

    def test_fewer_than_three_jobs_no_score(self):
        """TC-28a: With 2 completed jobs the calculator returns no score (Not Enough Data Yet)."""
        result = calculate(Evidence(completed=2, accepted=2, on_time=2, ratings=[5, 5]))
        self.assertIsNone(result.score)
        self.assertFalse(result.has_score)
        self.assertEqual(result.confidence, "none")
        self.assertTrue(all(v is None for v in result.components.values()))

    def test_exactly_three_jobs_low_confidence(self):
        """TC-EX-01: Exactly 3 completed jobs give a score with low confidence."""
        result = calculate(Evidence(completed=3, accepted=3, on_time=3))
        self.assertIsNotNone(result.score)
        self.assertEqual(result.confidence, "low")

    def test_confidence_bands(self):
        """TC-EX-02: Confidence is none below 3 jobs, low for 3-5, medium for 6-14 and high from 15."""
        cases = {0: "none", 2: "none", 3: "low", 5: "low", 6: "medium", 14: "medium", 15: "high", 40: "high"}
        for n, expected in cases.items():
            self.assertEqual(calc.confidence_for(n), expected, n)

    def test_all_cancellations(self):
        """TC-EX-03: A worker who cancels far more accepted jobs than they complete gets cancellation 0 and a low score."""
        result = calculate(Evidence(completed=3, accepted=13, worker_cancelled_after_accept=10, on_time=3))
        self.assertEqual(result.components["cancellation"], 0.0)
        self.assertAlmostEqual(result.components["completion"], 23.1, places=1)
        self.assertGreaterEqual(result.score, 0)
        clean = calculate(Evidence(completed=3, accepted=3, on_time=3))
        self.assertLess(result.score, clean.score - 30)
        only_cancelled = calculate(Evidence(completed=0, accepted=5, worker_cancelled_after_accept=5))
        self.assertIsNone(only_cancelled.score)

    def test_complaints_cap_at_zero(self):
        """TC-EX-04: Many upheld complaints floor the complaint component at 0, never negative."""
        result = calculate(Evidence(completed=3, accepted=3, on_time=3, upheld_complaints=5))
        self.assertEqual(result.components["complaint"], 0.0)
        self.assertTrue(0 <= result.score <= 100)

    def test_price_consistency_boundaries(self):
        """TC-EX-05: Price consistency is 1 within ±10%, falls linearly to 0 at 50% deviation and is None without a quote."""
        self.assertEqual(price_consistency(1000, 1000), 1.0)
        self.assertEqual(price_consistency(1000, 1100), 1.0)
        self.assertEqual(price_consistency(1000, 900), 1.0)
        self.assertAlmostEqual(price_consistency(1000, 1300), 0.5)
        self.assertAlmostEqual(price_consistency(1000, 700), 0.5)
        self.assertAlmostEqual(price_consistency(1000, 1500), 0.0)
        self.assertEqual(price_consistency(1000, 2000), 0.0)
        self.assertLess(price_consistency(1000, 1101), 1.0)
        self.assertIsNone(price_consistency(0, 500))
        self.assertIsNone(price_consistency(None, 500))
        self.assertIsNone(price_consistency(1000, None))

    def test_bayesian_average(self):
        """TC-EX-06: The Bayesian average pulls a single 5-star review towards 3.5."""
        self.assertAlmostEqual(calc.bayes_avg([5]), (3 * 3.5 + 5) / 4)
        self.assertAlmostEqual(calc.bayes_avg([]), 3.5)
        self.assertAlmostEqual(calc.bayes_avg_from_summary(Decimal("4.5"), 6), calc.bayes_avg([4.5] * 6))

    def test_score_always_in_range(self):
        """TC-EX-07: Best and worst evidence keep the score within 0-100."""
        best = calculate(Evidence(completed=20, accepted=20, on_time=20, ratings=[5] * 20, prices=[(100, 100)] * 20))
        worst = calculate(Evidence(completed=3, accepted=10, worker_cancelled_after_accept=7, on_time=0,
                                   ratings=[1] * 3, upheld_complaints=3, prices=[(100, 300)] * 3))
        self.assertTrue(90 <= best.score <= 100)
        self.assertTrue(0 <= worst.score < 20)


class TrustEngineDbTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plumbing = make_category("Plumbing", "plumbing")
        cls.alpha1 = make_area("Alpha 1", zone="Alpha")
        cls.customer = make_customer()

    def setUp(self):
        self.worker = make_worker(categories=[self.plumbing], areas=[self.alpha1])

    def test_two_jobs_not_enough_data(self):
        """TC-28: A worker with 2 completed jobs has no score and shows "Not Enough Data Yet" with 2 of 3."""
        make_completed_bookings(self.worker, self.customer, 2)
        row = recalculate(self.worker)
        self.worker.refresh_from_db()
        self.assertIsNone(row.score)
        self.assertIsNone(self.worker.trust_score)
        self.assertEqual(self.worker.completed_jobs, 2)
        info = breakdown(self.worker)
        self.assertFalse(info["has_score"])
        self.assertEqual((info["completed"], info["min_jobs"]), (2, 3))

        response = self.client.get(reverse("workers:profile", args=[self.worker.pk]))
        self.assertContains(response, "Not Enough Data Yet")
        self.assertContains(response, "2 of 3")

    def test_complaints_open_or_dismissed_do_not_count(self):
        """TC-31: One open and one dismissed complaint leave the complaint component at 100."""
        bookings = make_completed_bookings(self.worker, self.customer, 3)
        make_complaint(bookings[0], status=ComplaintStatus.OPEN)
        make_complaint(bookings[1], status=ComplaintStatus.DISMISSED)
        row = recalculate(self.worker)
        self.assertEqual(row.complaint, Decimal("100.0"))
        self.assertEqual(row.evidence["upheld_complaints"], 0)

    def test_completion_creates_history(self):
        """TC-32: Completing a booking creates a TrustScoreHistory row with trigger "booking"."""
        make_completed_bookings(self.worker, self.customer, 2)
        booking = make_booking(self.customer, self.worker, status=BookingStatus.IN_PROGRESS)
        self.assertFalse(TrustScoreHistory.objects.filter(worker=self.worker).exists())
        with self.captureOnCommitCallbacks(execute=True):
            change_status(booking.pk, BookingStatus.COMPLETED, self.worker.user, final_price=Decimal("500"))
        rows = TrustScoreHistory.objects.filter(worker=self.worker)
        self.assertEqual(rows.count(), 1)
        self.assertEqual(rows[0].trigger, "booking")
        self.assertEqual(rows[0].jobs_considered, 3)
        self.worker.refresh_from_db()
        self.assertIsNotNone(self.worker.trust_score)
        self.assertEqual(self.worker.completed_jobs, 3)

    def test_worker_cancellation_counts(self):
        """TC-32b: A worker cancelling an accepted booking recalculates the score and lowers the cancellation component."""
        make_completed_bookings(self.worker, self.customer, 3)
        recalculate(self.worker)
        booking = make_booking(self.customer, self.worker, status=BookingStatus.ACCEPTED)
        with self.captureOnCommitCallbacks(execute=True):
            change_status(booking.pk, BookingStatus.CANCELLED, self.worker.user, reason="Fell ill")
        row = TrustScoreHistory.objects.filter(worker=self.worker).first()
        self.assertEqual(row.trigger, "booking")
        self.assertLess(row.cancellation, Decimal("100"))
        self.assertLess(row.score, Decimal("100"))
