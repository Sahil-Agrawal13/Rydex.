"""
DATABASE MODELS

LESSON: A model is a Python class that becomes a database table.
Each attribute (CharField, DateTimeField...) becomes a column.
Django writes the SQL for you. You change a model, run `makemigrations`
and `migrate`, and the database follows.
"""
import secrets

from django.contrib.auth.models import User
from django.db import models
from django.db.models import Avg


class Profile(models.Model):
    """Extra details about a user (Django's User only has name, email, password)."""

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    phone = models.CharField(max_length=15, blank=True)
    city = models.CharField(max_length=60, blank=True)
    licence_number = models.CharField("driving licence number", max_length=30, blank=True)
    licence_verified = models.BooleanField(default=False)

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class Vehicle(models.Model):
    class Type(models.TextChoices):
        SCOOTY = "scooty", "Scooty"
        BIKE = "bike", "Bike"
        CAR = "car", "Car"

    class Status(models.TextChoices):
        PENDING = "pending", "Waiting for approval"
        APPROVED = "approved", "Live"
        REJECTED = "rejected", "Rejected"

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="vehicles")
    vehicle_type = models.CharField(max_length=10, choices=Type.choices)
    name = models.CharField("make and model", max_length=80)
    registration = models.CharField("registration number", max_length=20)
    city = models.CharField(max_length=60)
    description = models.TextField(blank=True)
    price_per_day = models.PositiveIntegerField("price per day (₹)")
    price_per_hour = models.PositiveIntegerField(
        "price per hour (₹)", null=True, blank=True,
        help_text="Optional. If blank, we use one sixth of the day price.",
    )
    available_from = models.DateField()
    available_to = models.DateField()
    photo = models.ImageField(upload_to="vehicles/", blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.registration})"

    @property
    def hourly_rate(self):
        return self.price_per_hour or round(self.price_per_day / 6)

    @property
    def masked_registration(self):
        """Show only the last 4 characters publicly, for owner privacy."""
        reg = self.registration
        return "•" * max(len(reg) - 4, 0) + reg[-4:]

    @property
    def average_rating(self):
        return self.bookings.filter(rating__isnull=False).aggregate(a=Avg("rating"))["a"]

    @property
    def rating_count(self):
        return self.bookings.filter(rating__isnull=False).count()


def make_pin():
    """A 4-digit handover PIN. `secrets` is safer than `random` for codes."""
    return str(1000 + secrets.randbelow(9000))


class Booking(models.Model):
    class Status(models.TextChoices):
        BOOKED = "booked", "Booked"
        ACTIVE = "active", "On the road"
        RETURNED = "returned", "Returned, awaiting owner check"
        DISPUTED = "disputed", "Damage under review"
        SETTLED = "settled", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    # Bookings in these states block the vehicle for those dates.
    BLOCKING = [Status.BOOKED, Status.ACTIVE, Status.RETURNED, Status.DISPUTED]

    vehicle = models.ForeignKey(Vehicle, on_delete=models.PROTECT, related_name="bookings")
    renter = models.ForeignKey(User, on_delete=models.PROTECT, related_name="trips")
    start = models.DateTimeField()
    end = models.DateTimeField()
    hours = models.PositiveIntegerField()

    # Money (whole rupees)
    base_amount = models.PositiveIntegerField(help_text="Owner's price for the trip")
    fee_amount = models.PositiveIntegerField(help_text="Rydex fee paid by the renter")
    deposit_amount = models.PositiveIntegerField(help_text="Refundable deposit")

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.BOOKED)
    handover_pin = models.CharField(max_length=4, default=make_pin)

    # Damage claim
    damage_description = models.TextField(blank=True)
    damage_photo = models.ImageField(upload_to="damage/", blank=True)
    damage_charge = models.PositiveIntegerField(default=0, help_text="Admin: amount taken from the deposit")
    resolution_note = models.CharField(max_length=200, blank=True, help_text="Admin: note shown to both sides")

    # Settlement results
    refund_amount = models.PositiveIntegerField(null=True, blank=True)
    owner_payout = models.PositiveIntegerField(default=0)
    fee_kept = models.PositiveIntegerField(default=0, help_text="Rydex fee actually earned")

    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.vehicle.name} · {self.renter.username} · {self.get_status_display()}"

    @property
    def rental_total(self):
        return self.base_amount + self.fee_amount

    @property
    def paid_total(self):
        return self.rental_total + self.deposit_amount

    @property
    def owner(self):
        return self.vehicle.owner
