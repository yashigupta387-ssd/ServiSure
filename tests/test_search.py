"""Search, filtering and sorting (report test cases TC-13 to TC-15)."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from .factories import make_area, make_category, make_worker


class SearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plumbing = make_category("Plumbing", "plumbing")
        cls.electrical = make_category("Electrical", "electrical")
        cls.carpentry = make_category("Carpentry", "carpentry")
        cls.alpha1 = make_area("Alpha 1", zone="Alpha")
        cls.alpha2 = make_area("Alpha 2", zone="Alpha")
        cls.beta1 = make_area("Beta 1", zone="Beta")

    def _ids(self, response):
        return [rec.worker.pk for rec in response.context["page"]]

    def test_category_and_area_filter(self):
        """TC-13: Searching plumbing in Alpha 1 returns only plumbers serving Alpha 1 or its zone."""
        local = make_worker(categories=[self.plumbing], areas=[self.alpha1])
        same_zone = make_worker(categories=[self.plumbing], areas=[self.alpha2])
        other_zone = make_worker(categories=[self.plumbing], areas=[self.beta1])
        electrician = make_worker(categories=[self.electrical], areas=[self.alpha1])
        unlisted = make_worker(categories=[self.plumbing], areas=[self.alpha1], headline="")

        response = self.client.get(reverse("workers:search"), {"category": "plumbing", "area": self.alpha1.pk})
        self.assertEqual(response.status_code, 200)
        ids = self._ids(response)
        self.assertCountEqual(ids, [local.pk, same_zone.pk])
        for excluded in (other_zone, electrician, unlisted):
            self.assertNotIn(excluded.pk, ids)
        # The provider in the selected locality ranks above the one only in the same zone.
        self.assertEqual(ids[0], local.pk)

    def test_sort_by_trust(self):
        """TC-14: sort=trust orders scored workers by descending Trust Score with Not-Enough-Data workers after them."""
        w70 = make_worker(categories=[self.plumbing], areas=[self.alpha1], trust_score=Decimal("70.0"), completed_jobs=5)
        new = make_worker(categories=[self.plumbing], areas=[self.alpha1], completed_jobs=1)
        w90 = make_worker(categories=[self.plumbing], areas=[self.alpha1], trust_score=Decimal("90.0"), completed_jobs=9)
        new2 = make_worker(categories=[self.plumbing], areas=[self.alpha1], completed_jobs=0)
        w80 = make_worker(categories=[self.plumbing], areas=[self.alpha1], trust_score=Decimal("80.0"), completed_jobs=7)

        response = self.client.get(reverse("workers:search"),
                                   {"category": "plumbing", "area": self.alpha1.pk, "sort": "trust"})
        ids = self._ids(response)
        self.assertEqual(ids[:3], [w90.pk, w80.pk, w70.pk])
        self.assertCountEqual(ids[3:], [new.pk, new2.pk])

    def test_no_matches_message(self):
        """TC-15: A search with no matching providers shows "No providers found"."""
        make_worker(categories=[self.plumbing], areas=[self.alpha1])
        response = self.client.get(reverse("workers:search"), {"category": "carpentry", "area": self.beta1.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total"], 0)
        self.assertContains(response, "No providers found")
