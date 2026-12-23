"""Explainable recommendations and fair discovery (report test cases TC-33 to TC-35)."""
from decimal import Decimal

from django.conf import settings
from django.test import TestCase

from apps.recommendations.engine import Context, recommend

from .factories import make_area, make_category, make_customer, make_worker


class RecommendationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plumbing = make_category("Plumbing", "plumbing")
        cls.electrical = make_category("Electrical", "electrical")
        cls.alpha1 = make_area("Alpha 1", zone="Alpha")
        cls.alpha2 = make_area("Alpha 2", zone="Alpha")
        cls.beta1 = make_area("Beta 1", zone="Beta")

    def _established(self, n, area=None, score=Decimal("88.0")):
        return [
            make_worker(categories=[self.plumbing], areas=[area or self.alpha1], trust_score=score - i,
                        completed_jobs=8, avg_rating=Decimal("4.60"), review_count=6)
            for i in range(n)
        ]

    def test_local_worker_ranked_higher(self):
        """TC-33: Of two otherwise equal workers, the one in the selected locality ranks higher and its reason names the locality."""
        nearby = make_worker(categories=[self.plumbing], areas=[self.alpha2], trust_score=Decimal("80.0"),
                             completed_jobs=5, avg_rating=Decimal("4.20"), review_count=4)
        local = make_worker(categories=[self.plumbing], areas=[self.alpha1], trust_score=Decimal("80.0"),
                            completed_jobs=5, avg_rating=Decimal("4.20"), review_count=4)
        recs = recommend(Context(category=self.plumbing, area=self.alpha1))
        ids = [r.worker.pk for r in recs]
        self.assertEqual(ids[:2], [local.pk, nearby.pk])
        self.assertGreater(recs[0].score, recs[1].score)
        self.assertEqual(recs[0].factors["area"], 1.0)
        self.assertEqual(recs[1].factors["area"], 0.5)
        self.assertIn("Alpha 1", recs[0].reason)

    def test_fair_discovery_slot(self):
        """TC-34: With 6+ established workers ranked above a new eligible worker, the new worker takes position 6 with "New on ServiSure"."""
        limit = settings.SERVISURE["RECOMMENDATION_LIMIT"]
        self.assertEqual(limit, 6)
        established = self._established(7)
        newcomer = make_worker(categories=[self.plumbing], areas=[self.alpha1], completed_jobs=0)
        recs = recommend(Context(category=self.plumbing, area=self.alpha1))
        self.assertEqual(len(recs), limit)
        self.assertEqual(recs[5].worker.pk, newcomer.pk)
        self.assertTrue(recs[5].fair_discovery)
        self.assertIn("New on ServiSure", recs[5].reason)
        for rec in recs[:5]:
            self.assertFalse(rec.fair_discovery)
            self.assertIn(rec.worker.pk, [w.pk for w in established])

    def test_fair_discovery_requires_eligibility(self):
        """TC-34b: A new worker outside the locality's zone is not promoted by fair discovery."""
        self._established(7)
        far_newcomer = make_worker(categories=[self.plumbing], areas=[self.beta1], completed_jobs=0)
        recs = recommend(Context(category=self.plumbing, area=self.alpha1))
        self.assertNotIn(far_newcomer.pk, [r.worker.pk for r in recs])
        self.assertFalse(any(r.fair_discovery for r in recs))

    def test_every_recommendation_has_reason(self):
        """TC-35: Every recommendation carries a non-empty explanation in every context."""
        self._established(4)
        make_worker(categories=[self.plumbing], areas=[self.alpha2], completed_jobs=1)
        make_worker(categories=[self.electrical], areas=[self.beta1], completed_jobs=0, is_available=False)
        make_worker(categories=[self.electrical, self.plumbing], areas=[self.beta1], trust_score=Decimal("55.0"),
                    completed_jobs=4, avg_rating=Decimal("3.00"), review_count=3)
        customer = make_customer(locality=self.alpha1)
        contexts = [
            Context(),
            Context(category=self.plumbing),
            Context(area=self.beta1),
            Context(category=self.plumbing, area=self.alpha1),
            Context(category=self.electrical, area=self.alpha1, budget=Decimal("300")),
            Context(area=customer.locality, customer=customer),
        ]
        for ctx in contexts:
            recs = recommend(ctx)
            self.assertTrue(recs, f"no recommendations for {ctx}")
            for rec in recs:
                self.assertTrue(rec.reason.strip(), f"empty reason for {rec.worker} in {ctx}")
