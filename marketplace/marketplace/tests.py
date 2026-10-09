"""
TESTS

LESSON: Tests are code that checks your code. Run them with:  python manage.py test
Every time you change something, run them. If they pass, you did not break the rules.
"""
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from . import services
from .models import Booking, Profile, Vehicle


def make_world():
    owner = User.objects.create_user("owner@x.com", "owner@x.com", "pw12345678", first_name="Owner")
    renter = User.objects.create_user("renter@x.com", "renter@x.com", "pw12345678", first_name="Renter")
    for u in (owner, renter):
        Profile.objects.create(user=u, licence_number="OD0220190001234")
    today = timezone.localdate()
    vehicle = Vehicle.objects.create(
        owner=owner, vehicle_type="scooty", name="Test Activa", registration="OD02AB1234", city="Bhubaneswar",
        price_per_day=360, price_per_hour=60, available_from=today, available_to=today + timedelta(days=30),
        status=Vehicle.Status.APPROVED)
    return owner, renter, vehicle


def window(hours_from_now=48, length=8):
    start = timezone.now() + timedelta(hours=hours_from_now)
    return start, start + timedelta(hours=length)


class PricingTests(TestCase):
    def test_hourly_price_with_fee_and_deposit(self):
        _, _, v = make_world()
        s, e = window(length=5)
        q = services.calculate_quote(v, s, e)
        self.assertEqual((q.hours, q.base, q.fee, q.deposit), (5, 300, 45, 600))
        self.assertEqual(q.pay_now, 300 + 45 + 600)

    def test_day_price_is_used_when_cheaper(self):
        _, _, v = make_world()
        s, e = window(length=20)   # 20h x 60 = 1200, one day = 360
        self.assertEqual(services.calculate_quote(v, s, e).base, 360)


class AvailabilityTests(TestCase):
    def test_overlap_is_blocked_but_back_to_back_is_fine(self):
        _, renter, v = make_world()
        s, e = window()
        services.create_booking(v, renter, s, e)
        other = User.objects.create_user("o2@x.com", password="pw12345678")
        with self.assertRaises(ValidationError):
            services.create_booking(v, other, s + timedelta(hours=2), e + timedelta(hours=2))
        services.create_booking(v, other, e, e + timedelta(hours=3))   # starts exactly when first ends

    def test_cannot_book_own_vehicle_or_outside_dates(self):
        owner, renter, v = make_world()
        s, e = window()
        with self.assertRaises(ValidationError):
            services.create_booking(v, owner, s, e)
        far = timezone.now() + timedelta(days=60)
        with self.assertRaises(ValidationError):
            services.create_booking(v, renter, far, far + timedelta(hours=3))


class LifecycleTests(TestCase):
    def setUp(self):
        self.owner, self.renter, self.v = make_world()
        s, e = window()
        self.b = services.create_booking(self.v, self.renter, s, e)

    def test_happy_path_settles_with_full_refund(self):
        with self.assertRaises(ValidationError):
            services.confirm_handover(self.b, "0000" if self.b.handover_pin != "0000" else "1111")
        services.confirm_handover(self.b, self.b.handover_pin)
        services.mark_returned(self.b)
        services.owner_satisfied(self.b)
        self.b.refresh_from_db()
        self.assertEqual(self.b.status, Booking.Status.SETTLED)
        self.assertEqual(self.b.refund_amount, self.b.deposit_amount)
        self.assertEqual(self.b.owner_payout, self.b.base_amount)
        self.assertEqual(self.b.fee_kept, self.b.fee_amount)

    def test_damage_claim_resolution_caps_at_deposit(self):
        services.confirm_handover(self.b, self.b.handover_pin)
        services.mark_returned(self.b)
        services.owner_report_damage(self.b, "Mirror broken", "damage/x.jpg")
        services.resolve_claim(self.b, 10**6, "Verified")
        self.b.refresh_from_db()
        self.assertEqual(self.b.damage_charge, self.b.deposit_amount)
        self.assertEqual(self.b.refund_amount, 0)
        self.assertEqual(self.b.owner_payout, self.b.base_amount + self.b.deposit_amount)

    def test_early_cancel_refunds_everything(self):
        services.cancel_booking(self.b)
        self.b.refresh_from_db()
        self.assertEqual(self.b.refund_amount, self.b.paid_total)
        self.assertEqual(self.b.fee_kept, 0)

    def test_late_cancel_keeps_fee_and_half_rental(self):
        s, e = window(hours_from_now=5)
        late = services.create_booking(self.v, self.renter, s, e)
        services.cancel_booking(late)
        late.refresh_from_db()
        self.assertEqual(late.fee_kept, late.fee_amount)
        self.assertEqual(late.owner_payout, round(late.base_amount * 0.5))
        self.assertEqual(late.refund_amount + late.owner_payout + late.fee_kept, late.paid_total)


class WebTests(TestCase):
    def setUp(self):
        self.owner, self.renter, self.v = make_world()

    def test_public_pages_load(self):
        for name in ("home", "browse", "register", "login"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("vehicle", args=[self.v.pk])).status_code, 200)

    def test_private_pages_redirect_to_login(self):
        for name in ("trips", "owner", "vehicle_new"):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302)
            self.assertIn("/login/", r["Location"])

    def test_manage_page_is_staff_only(self):
        self.client.login(username="renter@x.com", password="pw12345678")
        self.assertEqual(self.client.get(reverse("manage")).status_code, 302)
        User.objects.filter(username="renter@x.com").update(is_staff=True)
        self.assertEqual(self.client.get(reverse("manage")).status_code, 200)

    def test_register_then_book_through_the_website(self):
        r = self.client.post(reverse("register"), {
            "full_name": "New User", "email": "new@x.com", "phone": "9876543210", "city": "Bhubaneswar",
            "password1": "StrongPass#2026", "password2": "StrongPass#2026"})
        self.assertRedirects(r, reverse("home"))
        s, e = window()
        fmt = "%Y-%m-%dT%H:%M"
        local = lambda d: timezone.localtime(d).strftime(fmt)
        r = self.client.post(reverse("vehicle", args=[self.v.pk]),
                             {"start": local(s), "end": local(e), "licence_number": "OD0220200009999"})
        self.assertRedirects(r, reverse("trips"))
        self.assertEqual(Booking.objects.filter(renter__username="new@x.com").count(), 1)
        self.assertEqual(Profile.objects.get(user__username="new@x.com").licence_number, "OD0220200009999")

    def test_browse_hides_booked_vehicle(self):
        s, e = window()
        services.create_booking(self.v, self.renter, s, e)
        fmt = "%Y-%m-%dT%H:%M"
        r = self.client.get(reverse("browse"), {"start": timezone.localtime(s).strftime(fmt),
                                                "end": timezone.localtime(e).strftime(fmt)})
        self.assertEqual(len(r.context["cards"]), 0)

    def test_other_users_cannot_act_on_a_booking(self):
        s, e = window()
        b = services.create_booking(self.v, self.renter, s, e)
        self.client.login(username="owner@x.com", password="pw12345678")
        self.assertEqual(self.client.post(reverse("trip_cancel", args=[b.pk])).status_code, 404)
        self.client.login(username="renter@x.com", password="pw12345678")
        self.assertEqual(self.client.post(reverse("owner_satisfied", args=[b.pk])).status_code, 404)


class DashboardRenderTests(TestCase):
    """Pages with real data in every booking status should render without errors."""

    def test_trips_and_owner_pages_render_every_status(self):
        owner, renter, v = make_world()
        for i, status in enumerate(Booking.Status.values):
            s = timezone.now() + timedelta(hours=48 + i * 12)
            b = services.create_booking(v, renter, s, s + timedelta(hours=4))
            Booking.objects.filter(pk=b.pk).update(
                status=status, refund_amount=100, damage_description="Dent" if status == "disputed" else "")
        self.client.login(username="renter@x.com", password="pw12345678")
        r = self.client.get(reverse("trips"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Handover PIN")
        self.client.login(username="owner@x.com", password="pw12345678")
        r = self.client.get(reverse("owner"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Hand over vehicle")
        self.assertContains(r, "Satisfied")
