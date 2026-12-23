"""Worker profile management and photo upload (report test cases TC-10 to TC-12)."""
import os
import shutil
import tempfile
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.accounts.models import Role
from apps.workers.models import WorkerProfile

from .factories import make_area, make_category, make_user

TEMP_MEDIA = tempfile.mkdtemp(prefix="servisure-test-media-")


def profile_post_data(areas, **overrides):
    data = {
        "headline": "Plumber and electrician – leak repair and wiring",
        "bio": "Ten years of experience with bathroom fittings, leak repair and home wiring.",
        "experience_years": 10,
        "base_price": "400",
        "is_available": "on",
        "working_days": ["0", "1", "2", "3", "4", "5"],
        "service_areas": [a.pk for a in areas],
    }
    data.update(overrides)
    return data


def noise_png(width, height):
    """A real PNG of random noise; noise barely compresses, so the file is about width*height*3 bytes."""
    img = Image.frombytes("RGB", (width, height), os.urandom(width * height * 3))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class WorkerProfileTests(TestCase):
    def setUp(self):
        self.plumbing = make_category("Plumbing", "plumbing")
        self.electrical = make_category("Electrical", "electrical")
        self.cleaning = make_category("Cleaning", "cleaning")
        self.alpha1 = make_area("Alpha 1", zone="Alpha")
        self.beta1 = make_area("Beta 1", zone="Beta")
        self.gamma1 = make_area("Gamma 1", zone="Gamma")
        self.delta1 = make_area("Delta 1", zone="Delta")
        self.user = make_user(roles=(Role.WORKER,), first_name="Ramesh", last_name="Kumar")
        self.client.force_login(self.user)

    def test_worker_profile_listed_in_search(self):
        """TC-10: A worker saves a profile with 2 categories and 3 areas and is then listed in search for them."""
        areas = [self.alpha1, self.beta1, self.gamma1]
        response = self.client.post(reverse("workers:edit_profile"), profile_post_data(areas))
        self.assertRedirects(response, reverse("workers:services"), fetch_redirect_response=False)
        for cat, price in ((self.plumbing, "350"), (self.electrical, "450")):
            response = self.client.post(reverse("workers:services"),
                                        {"category": cat.pk, "price": price, "price_unit": "visit"})
            self.assertRedirects(response, reverse("workers:services"), fetch_redirect_response=False)

        worker = WorkerProfile.objects.get(user=self.user)
        self.assertEqual(worker.services.count(), 2)
        self.assertEqual(worker.service_areas.count(), 3)
        self.assertTrue(worker.is_listed)
        self.assertIn(worker, WorkerProfile.objects.listed())

        self.client.logout()  # search as an anonymous visitor (own profile is hidden from its owner)
        for cat in (self.plumbing, self.electrical):
            for area in areas:
                response = self.client.get(reverse("workers:search"), {"category": cat.slug, "area": area.pk})
                found = [rec.worker.pk for rec in response.context["page"]]
                self.assertIn(worker.pk, found, f"not listed for {cat} in {area}")
        response = self.client.get(reverse("workers:search"), {"category": self.cleaning.slug})
        self.assertNotIn(worker.pk, [rec.worker.pk for rec in response.context["page"]])
        response = self.client.get(reverse("workers:search"), {"area": self.delta1.pk})
        self.assertNotIn(worker.pk, [rec.worker.pk for rec in response.context["page"]])


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class PhotoUploadTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def setUp(self):
        self.area = make_area("Alpha 1", zone="Alpha")
        self.user = make_user(roles=(Role.WORKER,))
        self.client.force_login(self.user)

    def test_non_image_with_jpg_name_rejected(self):
        """TC-11: A non-image file named photo.jpg is rejected with a "valid image" error."""
        fake = SimpleUploadedFile("photo.jpg", b"This is plain text, not a JPEG image." * 10, content_type="image/jpeg")
        response = self.client.post(reverse("workers:edit_profile"), profile_post_data([self.area], photo=fake))
        self.assertEqual(response.status_code, 200)
        errors = " ".join(response.context["form"].errors.get("photo", []))
        self.assertIn("valid image", errors)
        self.assertFalse(WorkerProfile.objects.get(user=self.user).photo)

    def test_photo_over_2mb_rejected(self):
        """TC-12: A real image larger than 2 MB is rejected with a size error."""
        data = noise_png(1000, 1000)
        self.assertGreater(len(data), 2 * 1024 * 1024)
        big = SimpleUploadedFile("big.png", data, content_type="image/png")
        response = self.client.post(reverse("workers:edit_profile"), profile_post_data([self.area], photo=big))
        self.assertEqual(response.status_code, 200, "an image over 2 MB was accepted")
        errors = " ".join(response.context["form"].errors.get("photo", []))
        self.assertIn("2 MB", errors)
        self.assertFalse(WorkerProfile.objects.get(user=self.user).photo)

    def test_valid_photo_resized(self):
        """TC-12b: A valid small photo is accepted and stored at most 600x600 pixels."""
        img = Image.new("RGB", (1200, 900), (200, 120, 40))
        buf = BytesIO()
        img.save(buf, format="JPEG")
        photo = SimpleUploadedFile("face.jpg", buf.getvalue(), content_type="image/jpeg")
        response = self.client.post(reverse("workers:edit_profile"), profile_post_data([self.area], photo=photo))
        self.assertEqual(response.status_code, 302)
        worker = WorkerProfile.objects.get(user=self.user)
        self.assertTrue(worker.photo)
        with Image.open(worker.photo.path) as stored:
            self.assertLessEqual(max(stored.size), 600)
