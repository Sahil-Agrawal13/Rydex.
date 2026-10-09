"""
BUSINESS RULES (the "brain" of Rydex)

LESSON: Keep rules like pricing, availability and refunds in ONE place,
separate from views and templates. Then you can test them easily and
reuse them from the website, the admin portal, or a future mobile app.
"""
import math
from dataclasses import dataclass
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Booking, Vehicle


# ---------------------------------------------------------------- pricing
@dataclass
class Quote:
    hours: int
    base: int      # what the owner earns
    fee: int       # Rydex fee, paid by the renter on top
    deposit: int   # refundable

    @property
    def rental_total(self):
        return self.base + self.fee

    @property
    def pay_now(self):
        return self.rental_total + self.deposit


def calculate_quote(vehicle, start, end):
    """Price a trip: the cheaper of hourly or per-day pricing, plus fee and deposit."""
    hours = max(1, math.ceil((end - start).total_seconds() / 3600))
    by_hour = hours * vehicle.hourly_rate
    by_day = math.ceil(hours / 24) * vehicle.price_per_day
    base = min(by_hour, by_day)
    fee = round(base * settings.RYDEX_FEE_RATE)
    deposit = base * settings.RYDEX_DEPOSIT_MULTIPLIER
    return Quote(hours=hours, base=base, fee=fee, deposit=deposit)


# ----------------------------------------------------------- availability
def _local_day_bounds(vehicle):
    """The owner picks dates; convert them to exact start/end moments."""
    tz = timezone.get_current_timezone()
    opens = timezone.make_aware(datetime.combine(vehicle.available_from, time.min), tz)
    closes = timezone.make_aware(datetime.combine(vehicle.available_to, time.max), tz)
    return opens, closes


def availability_problem(vehicle, start, end, exclude_booking_id=None):
    """Return a message explaining why a vehicle is NOT free, or None if it is free."""
    if vehicle.status != Vehicle.Status.APPROVED:
        return "This vehicle is not live yet."
    if end <= start:
        return "Return time must be after pick-up."
    if start < timezone.now() - timedelta(minutes=1):
        return "Pick-up time is in the past."
    opens, closes = _local_day_bounds(vehicle)
    if start < opens or end > closes:
        return "The owner has not opened these dates."
    clash = vehicle.bookings.filter(
        status__in=Booking.BLOCKING, start__lt=end, end__gt=start
    )
    if exclude_booking_id:
        clash = clash.exclude(pk=exclude_booking_id)
    if clash.exists():
        return "Someone has already booked part of this window."
    return None


def is_available(vehicle, start, end):
    return availability_problem(vehicle, start, end) is None


# --------------------------------------------------------------- booking
@transaction.atomic
def create_booking(vehicle, renter, start, end):
    """Create a booking. `atomic` means all-or-nothing, so we never half-save."""
    # Lock this vehicle's row so two people cannot book the same slot at once.
    vehicle = Vehicle.objects.select_for_update().get(pk=vehicle.pk)
    if vehicle.owner_id == renter.pk:
        raise ValidationError("You cannot book your own vehicle.")
    problem = availability_problem(vehicle, start, end)
    if problem:
        raise ValidationError(problem)
    q = calculate_quote(vehicle, start, end)
    return Booking.objects.create(
        vehicle=vehicle, renter=renter, start=start, end=end, hours=q.hours,
        base_amount=q.base, fee_amount=q.fee, deposit_amount=q.deposit,
    )


@transaction.atomic
def cancel_booking(booking):
    """Early cancel (24h+ before pick-up): full refund. Late cancel: owner keeps half, Rydex keeps fee."""
    if booking.status != Booking.Status.BOOKED:
        raise ValidationError("Only upcoming bookings can be cancelled.")
    if booking.start - timezone.now() < timedelta(hours=24):
        booking.owner_payout = round(booking.base_amount * 0.5)
        booking.fee_kept = booking.fee_amount
        booking.refund_amount = booking.deposit_amount + (booking.base_amount - booking.owner_payout)
    else:
        booking.owner_payout = 0
        booking.fee_kept = 0
        booking.refund_amount = booking.paid_total
    booking.status = Booking.Status.CANCELLED
    booking.save()
    return booking


def confirm_handover(booking, pin):
    """Owner hands the keys over after the renter shares the PIN."""
    if booking.status != Booking.Status.BOOKED:
        raise ValidationError("This booking is not waiting for handover.")
    if pin.strip() != booking.handover_pin:
        raise ValidationError("That PIN does not match. Ask the renter to check their booking.")
    booking.status = Booking.Status.ACTIVE
    booking.save()


def mark_returned(booking):
    if booking.status != Booking.Status.ACTIVE:
        raise ValidationError("This trip is not active.")
    booking.status = Booking.Status.RETURNED
    booking.save()


def owner_satisfied(booking):
    """Owner is happy: full deposit refunded, owner paid, Rydex keeps its fee."""
    if booking.status != Booking.Status.RETURNED:
        raise ValidationError("This booking is not waiting for your check.")
    booking.damage_charge = 0
    booking.refund_amount = booking.deposit_amount
    booking.owner_payout = booking.base_amount
    booking.fee_kept = booking.fee_amount
    booking.status = Booking.Status.SETTLED
    booking.save()


def owner_report_damage(booking, description, photo):
    if booking.status != Booking.Status.RETURNED:
        raise ValidationError("This booking is not waiting for your check.")
    booking.damage_description = description
    booking.damage_photo = photo
    booking.status = Booking.Status.DISPUTED
    booking.save()


@transaction.atomic
def resolve_claim(booking, damage_charge, note):
    """Admin decision. The charge can never be more than the deposit."""
    if booking.status != Booking.Status.DISPUTED:
        raise ValidationError("This booking has no open damage claim.")
    charge = max(0, min(int(damage_charge), booking.deposit_amount))
    booking.damage_charge = charge
    booking.resolution_note = note
    booking.refund_amount = booking.deposit_amount - charge
    booking.owner_payout = booking.base_amount + charge
    booking.fee_kept = booking.fee_amount
    booking.status = Booking.Status.SETTLED
    booking.save()
