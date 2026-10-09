"""
ADMIN PORTAL

LESSON: Register a model here and Django builds a full admin website for it
(search, filters, edit forms, permissions). This is your free admin portal at
/admin/. We add "actions" so you can approve listings in one click.
"""
from django.contrib import admin, messages
from django.core.exceptions import ValidationError

from . import services
from .models import Booking, Profile, Vehicle


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "phone", "city", "licence_number", "licence_verified")
    list_filter = ("licence_verified",)
    list_editable = ("licence_verified",)
    search_fields = ("user__first_name", "user__username", "phone", "licence_number")


@admin.register(Vehicle)
class VehicleAdmin(admin.ModelAdmin):
    list_display = ("name", "vehicle_type", "registration", "owner", "price_per_day", "status", "created_at")
    list_filter = ("status", "vehicle_type", "city")
    search_fields = ("name", "registration", "owner__first_name", "owner__username")
    actions = ["approve", "reject"]

    @admin.action(description="Approve selected listings (make them live)")
    def approve(self, request, queryset):
        n = queryset.update(status=Vehicle.Status.APPROVED)
        self.message_user(request, f"{n} listing(s) approved.")

    @admin.action(description="Reject selected listings")
    def reject(self, request, queryset):
        n = queryset.update(status=Vehicle.Status.REJECTED)
        self.message_user(request, f"{n} listing(s) rejected.")


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("id", "vehicle", "renter", "start", "end", "status", "base_amount", "fee_amount", "deposit_amount")
    list_filter = ("status",)
    search_fields = ("vehicle__name", "renter__first_name", "renter__username")
    readonly_fields = ("vehicle", "renter", "start", "end", "hours", "base_amount", "fee_amount",
                       "deposit_amount", "handover_pin", "damage_description", "damage_photo",
                       "refund_amount", "owner_payout", "fee_kept", "rating", "created_at")
    actions = ["settle_claims"]

    @admin.action(description="Settle selected damage claims (uses the damage charge saved on each)")
    def settle_claims(self, request, queryset):
        for booking in queryset:
            try:
                services.resolve_claim(booking, booking.damage_charge, booking.resolution_note or "Reviewed by Rydex")
            except ValidationError as err:
                self.message_user(request, f"Booking {booking.pk}: {err.messages[0]}", messages.ERROR)
            else:
                self.message_user(request, f"Booking {booking.pk} settled.")
