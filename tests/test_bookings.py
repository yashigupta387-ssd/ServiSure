"""Booking creation and the booking state machine (report test cases TC-16 to TC-23)."""
from datetime import timedelta

from django.contrib.messages import get_messages
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Notification
from apps.bookings.models import Booking, BookingEvent, BookingStatus
from apps.bookings.services import BookingError, create_booking
from apps.bookings.transitions import TransitionError, change_status

from .factories import (
    booking_post_data, future_local, make_area, make_booking, make_category, make_customer, make_worker,
)

ADDRESS = "Flat 1204, Tower C, Gaur City Test Society"


def _messages(response):
    return " ".join(str(m) for m in get_messages(response.wsgi_request))


class BookingBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.plumbing = make_category("Plumbing", "plumbing")
        cls.electrical = make_category("Electrical", "electrical")
        cls.alpha1 = make_area("Alpha 1", zone="Alpha")
        cls.customer = make_customer(first_name="Asha")
        cls.worker = make_worker(categories=[cls.plumbing], areas=[cls.alpha1], first_name="Ramesh")


class BookingCreationTests(BookingBase):
    def test_create_booking_pending(self):
        """TC-16: Creating a booking stores it as Pending, notifies the worker and logs a BookingEvent."""
        self.client.force_login(self.customer)
        response = self.client.post(reverse("bookings:create", args=[self.worker.pk]),
                                    booking_post_data(self.plumbing, self.alpha1, address=ADDRESS))
        booking = Booking.objects.get(customer=self.customer)
        self.assertRedirects(response, reverse("bookings:detail", args=[booking.pk]), fetch_redirect_response=False)
        self.assertEqual(booking.status, BookingStatus.PENDING)
        self.assertEqual(booking.worker, self.worker)
        self.assertEqual(booking.quoted_price, self.worker.price_for(self.plumbing))
        self.assertTrue(Notification.objects.filter(user=self.worker.user, message__contains=booking.reference).exists())
        event = BookingEvent.objects.get(booking=booking)
        self.assertEqual((event.from_status, event.to_status, event.actor), ("", BookingStatus.PENDING, self.customer))

    def test_past_date_rejected(self):
        """TC-17: A booking for a past date shows a form error and no booking is created."""
        self.client.force_login(self.customer)
        past = (timezone.localtime() - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")
        response = self.client.post(reverse("bookings:create", args=[self.worker.pk]),
                                    booking_post_data(self.plumbing, self.alpha1, when_str=past))
        self.assertEqual(response.status_code, 200)
        self.assertIn("future", " ".join(response.context["form"].errors.get("scheduled_at", [])))
        self.assertFalse(Booking.objects.exists())

    def test_category_not_offered_rejected(self):
        """TC-18: Booking a category the worker does not offer is rejected."""
        with self.assertRaisesMessage(BookingError, "does not offer"):
            when, _ = future_local()
            create_booking(self.customer, self.worker, category=self.electrical, area=self.alpha1, scheduled_at=when,
                           address=ADDRESS, description="Fan not working at all")
        self.client.force_login(self.customer)
        response = self.client.post(reverse("bookings:create", args=[self.worker.pk]),
                                    booking_post_data(self.electrical, self.alpha1))
        self.assertEqual(response.status_code, 200)
        self.assertIn("category", response.context["form"].errors)
        self.assertFalse(Booking.objects.exists())


class BookingTransitionTests(BookingBase):
    def _post_status(self, user, booking, new_status, **extra):
        self.client.force_login(user)
        return self.client.post(reverse("bookings:change", args=[booking.pk]), {"new_status": new_status, **extra})

    def test_worker_accepts(self):
        """TC-19: The worker accepts: status Accepted, customer notified, address shown to the worker only after acceptance."""
        booking = make_booking(self.customer, self.worker, address=ADDRESS)
        self.client.force_login(self.worker.user)
        pending_page = self.client.get(reverse("bookings:detail", args=[booking.pk]))
        self.assertEqual(pending_page.status_code, 200)
        self.assertFalse(pending_page.context["show_contact"])
        self.assertNotContains(pending_page, ADDRESS)

        response = self._post_status(self.worker.user, booking, BookingStatus.ACCEPTED)
        self.assertRedirects(response, reverse("bookings:detail", args=[booking.pk]), fetch_redirect_response=False)
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.ACCEPTED)
        self.assertIsNotNone(booking.accepted_at)
        self.assertTrue(Notification.objects.filter(user=self.customer, message__contains="accepted").exists())
        self.assertTrue(BookingEvent.objects.filter(booking=booking, to_status=BookingStatus.ACCEPTED,
                                                    actor=self.worker.user).exists())

        accepted_page = self.client.get(reverse("bookings:detail", args=[booking.pk]))
        self.assertTrue(accepted_page.context["show_contact"])
        self.assertContains(accepted_page, ADDRESS)

    def test_customer_cannot_accept(self):
        """TC-20: A customer POSTing "accept" on their own booking is refused and the booking is unchanged."""
        booking = make_booking(self.customer, self.worker)
        response = self._post_status(self.customer, booking, BookingStatus.ACCEPTED)
        self.assertEqual(response.status_code, 302)
        self.assertIn("not allowed", _messages(response))
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.PENDING)
        self.assertIsNone(booking.accepted_at)
        self.assertEqual(booking.events.count(), 1)

    def test_pending_to_completed_refused(self):
        """TC-21: Moving a booking straight from Pending to Completed is refused with "not allowed"."""
        booking = make_booking(self.customer, self.worker)
        with self.assertRaisesMessage(TransitionError, "not allowed"):
            change_status(booking.pk, BookingStatus.COMPLETED, self.worker.user, final_price=500)
        response = self._post_status(self.worker.user, booking, BookingStatus.COMPLETED, final_price="500")
        self.assertIn("not allowed", _messages(response))
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.PENDING)

    def test_complete_requires_final_price(self):
        """TC-22: Marking a job completed without a final price shows an error and it stays In Progress."""
        booking = make_booking(self.customer, self.worker, status=BookingStatus.IN_PROGRESS)
        response = self._post_status(self.worker.user, booking, BookingStatus.COMPLETED, final_price="")
        self.assertIn("final price", _messages(response))
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.IN_PROGRESS)
        self.assertIsNone(booking.final_price)

    def test_customer_late_cancel_refused(self):
        """TC-23: A customer cannot cancel an accepted booking 1 hour before the scheduled time."""
        booking = make_booking(self.customer, self.worker, status=BookingStatus.ACCEPTED,
                               scheduled_at=timezone.now() + timedelta(hours=1))
        response = self._post_status(self.customer, booking, BookingStatus.CANCELLED, reason="Plans changed")
        self.assertIn("2 hours", _messages(response))
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.ACCEPTED)
        self.assertEqual(booking.cancelled_by, "")

    def test_customer_early_cancel_allowed(self):
        """TC-23b: The same cancellation more than 2 hours before the slot is allowed and notifies the worker."""
        booking = make_booking(self.customer, self.worker, status=BookingStatus.ACCEPTED,
                               scheduled_at=timezone.now() + timedelta(hours=5))
        self._post_status(self.customer, booking, BookingStatus.CANCELLED, reason="Plans changed")
        booking.refresh_from_db()
        self.assertEqual(booking.status, BookingStatus.CANCELLED)
        self.assertEqual(booking.cancelled_by, "customer")
        self.assertTrue(Notification.objects.filter(user=self.worker.user, message__contains="cancelled").exists())


class SlotRuleTests(TestCase):
    """Booking rules checked on the server, not only by the form's dropdowns."""

    def setUp(self):
        from .factories import make_area, make_category, make_customer, make_worker
        self.cat = make_category("Plumbing", "plumbing")
        self.area = make_area("Alpha 1")
        self.other_area = make_area("Omicron 1", zone="Omicron–Mu")
        self.customer = make_customer()
        self.worker = make_worker(categories=[self.cat], areas=[self.area], working_days="0,1,2,3,4")

    def _next(self, weekday, hour=11):
        from datetime import timedelta
        from django.utils import timezone
        d = timezone.localtime() + timedelta(days=2)
        while d.weekday() != weekday:
            d += timedelta(days=1)
        return d.replace(hour=hour, minute=0, second=0, microsecond=0)

    def test_area_not_served_rejected(self):
        """TC-18b: create_booking refuses a locality the provider does not serve, even if the form is bypassed."""
        from apps.bookings.services import BookingError, create_booking
        with self.assertRaisesMessage(BookingError, "does not serve that locality"):
            create_booking(self.customer, self.worker, category=self.cat, area=self.other_area,
                           scheduled_at=self._next(0), address="Flat 1, Test", description="Leaking kitchen tap")

    def test_non_working_day_rejected(self):
        """TC-17b: A request for a day the provider does not work (Sunday) is refused with the working days listed."""
        from apps.bookings.services import BookingError, create_booking
        with self.assertRaisesMessage(BookingError, "does not work on Sundays"):
            create_booking(self.customer, self.worker, category=self.cat, area=self.area,
                           scheduled_at=self._next(6), address="Flat 1, Test", description="Leaking kitchen tap")

    def test_clashing_slot_rejected(self):
        """TC-17c: A request within 90 minutes of the provider's confirmed job is refused; a later slot is accepted."""
        from datetime import timedelta
        from apps.bookings.models import BookingStatus
        from apps.bookings.services import BookingError, create_booking
        from .factories import make_booking
        when = self._next(1)
        make_booking(self.customer, self.worker, status=BookingStatus.ACCEPTED, scheduled_at=when)
        with self.assertRaisesMessage(BookingError, "already has a confirmed job"):
            create_booking(self.customer, self.worker, category=self.cat, area=self.area,
                           scheduled_at=when + timedelta(hours=1), address="Flat 1, Test", description="Leaking kitchen tap")
        b = create_booking(self.customer, self.worker, category=self.cat, area=self.area,
                           scheduled_at=when + timedelta(hours=3), address="Flat 1, Test", description="Leaking kitchen tap")
        self.assertEqual(b.status, BookingStatus.PENDING)
