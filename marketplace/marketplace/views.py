"""
VIEWS

LESSON: A view is a Python function that receives a web request and returns a
response (usually an HTML page). Flow: URL -> view -> (models/services) -> template.
"""
from datetime import timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import ValidationError
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import services
from .forms import (BookingForm, DamageClaimForm, HandoverForm, RatingForm,
                    RegisterForm, SearchForm, VehicleForm)
from .models import Booking, Profile, Vehicle


# ----------------------------------------------------------------- helpers
def get_profile(user):
    """Every user should have a Profile. Create one if it is missing (e.g. admin accounts)."""
    return Profile.objects.get_or_create(user=user)[0]


def default_window():
    """Suggested times for forms: 2 hours from now, for 8 hours."""
    start = (timezone.localtime() + timedelta(hours=2)).replace(minute=0, second=0, microsecond=0)
    return {"start": start, "end": start + timedelta(hours=8)}


def flash_errors(request, error):
    for msg in error.messages:
        messages.error(request, msg)


# ------------------------------------------------------------------- pages
def home(request):
    featured = Vehicle.objects.filter(status=Vehicle.Status.APPROVED)[:3]
    return render(request, "marketplace/home.html", {
        "form": SearchForm(initial=default_window()),
        "featured": featured,
    })


def browse(request):
    form = SearchForm(request.GET or None, initial=default_window())
    vehicles = Vehicle.objects.filter(status=Vehicle.Status.APPROVED).select_related("owner")
    start = end = None
    selected_type = ""
    if form.is_valid():
        selected_type = form.cleaned_data["vehicle_type"]
        start, end = form.cleaned_data["start"], form.cleaned_data["end"]
        if selected_type:
            vehicles = vehicles.filter(vehicle_type=selected_type)

    cards = []
    for v in vehicles:
        quote = None
        if start and end:
            if not services.is_available(v, start, end):
                continue
            quote = services.calculate_quote(v, start, end)
        cards.append({"vehicle": v, "quote": quote})

    # Carry the chosen dates into vehicle links so the booking form is pre-filled.
    carry = urlencode({"start": request.GET["start"], "end": request.GET["end"]}) \
        if start and end else ""
    return render(request, "marketplace/browse.html", {
        "form": form, "cards": cards, "dated": bool(start and end),
        "start": start, "end": end, "carry": carry, "selected_type": selected_type,
        "types": Vehicle.Type.choices,
    })


def vehicle_detail(request, pk):
    vehicle = get_object_or_404(Vehicle.objects.select_related("owner"), pk=pk)
    user = request.user
    is_owner = user.is_authenticated and user == vehicle.owner
    if vehicle.status != Vehicle.Status.APPROVED and not (is_owner or user.is_staff):
        raise Http404

    profile = get_profile(user) if user.is_authenticated else None
    submitted = request.method == "POST" or "start" in request.GET
    data = (request.POST if request.method == "POST" else request.GET) if submitted else None
    form = BookingForm(data, initial=default_window(), profile=profile)

    quote = problem = None
    if form.is_valid():
        start, end = form.cleaned_data["start"], form.cleaned_data["end"]
        problem = services.availability_problem(vehicle, start, end)
        if not problem:
            quote = services.calculate_quote(vehicle, start, end)
        if request.method == "POST":
            if not user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if problem:
                messages.error(request, problem)
            else:
                try:
                    booking = services.create_booking(vehicle, user, start, end)
                except ValidationError as err:
                    flash_errors(request, err)
                else:
                    if "licence_number" in form.cleaned_data:
                        profile.licence_number = form.cleaned_data["licence_number"]
                        profile.save()
                    messages.success(request, "Booked. Your handover PIN is on the My trips page.")
                    return redirect("trips")

    upcoming = vehicle.bookings.filter(status__in=Booking.BLOCKING, end__gt=timezone.now()).order_by("start")
    return render(request, "marketplace/vehicle_detail.html", {
        "vehicle": vehicle, "form": form, "quote": quote, "problem": problem,
        "is_owner": is_owner, "upcoming": upcoming,
    })


# -------------------------------------------------------------------- auth
def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Account created. Welcome to Rydex.")
        return redirect(request.GET.get("next") or "home")
    return render(request, "marketplace/register.html", {"form": form})


# ------------------------------------------------------------ renter pages
@login_required
def trips(request):
    bookings = Booking.objects.filter(renter=request.user).select_related("vehicle")
    done = bookings.filter(status=Booking.Status.SETTLED).count()
    return render(request, "marketplace/trips.html", {
        "bookings": bookings, "done": done, "profile": get_profile(request.user),
        "rating_choices": [1, 2, 3, 4, 5],
    })


def _act(request, booking, func, ok, *args):
    """Run a service function, show a success or error message."""
    try:
        func(booking, *args)
    except ValidationError as err:
        flash_errors(request, err)
        return False
    messages.success(request, ok)
    return True


@login_required
@require_POST
def trip_cancel(request, pk):
    b = get_object_or_404(Booking, pk=pk, renter=request.user)
    if _act(request, b, services.cancel_booking, "Booking cancelled."):
        b.refresh_from_db()
        messages.info(request, f"₹{b.refund_amount:,} will be refunded.")
    return redirect("trips")


@login_required
@require_POST
def trip_return(request, pk):
    b = get_object_or_404(Booking, pk=pk, renter=request.user)
    _act(request, b, services.mark_returned, "Marked as returned. The owner will now check the vehicle.")
    return redirect("trips")


@login_required
@require_POST
def trip_rate(request, pk):
    b = get_object_or_404(Booking, pk=pk, renter=request.user, status=Booking.Status.SETTLED)
    form = RatingForm(request.POST)
    if form.is_valid() and b.rating is None:
        b.rating = form.cleaned_data["rating"]
        b.save(update_fields=["rating"])
        messages.success(request, "Thanks for rating your trip.")
    return redirect("trips")


# ------------------------------------------------------------- owner pages
@login_required
def owner_dashboard(request):
    vehicles = request.user.vehicles.all()
    bookings = Booking.objects.filter(vehicle__owner=request.user).select_related("vehicle", "renter")
    earned = bookings.filter(status__in=[Booking.Status.SETTLED, Booking.Status.CANCELLED]) \
        .aggregate(t=Sum("owner_payout"))["t"] or 0
    coming = bookings.filter(status__in=Booking.BLOCKING).aggregate(t=Sum("base_amount"))["t"] or 0
    return render(request, "marketplace/owner_dashboard.html", {
        "vehicles": vehicles, "bookings": bookings, "earned": earned, "coming": coming,
    })


@login_required
def vehicle_new(request):
    form = VehicleForm(request.POST or None, request.FILES or None,
                       initial={"city": get_profile(request.user).city})
    if request.method == "POST" and form.is_valid():
        vehicle = form.save(commit=False)
        vehicle.owner = request.user          # never trust the browser for this
        vehicle.save()
        messages.success(request, "Submitted. Rydex will review your listing.")
        return redirect("owner")
    return render(request, "marketplace/vehicle_form.html", {"form": form})


@login_required
@require_POST
def vehicle_remove(request, pk):
    v = get_object_or_404(Vehicle, pk=pk, owner=request.user)
    if v.bookings.filter(status__in=Booking.BLOCKING).exists():
        messages.error(request, "This vehicle has open bookings and cannot be removed.")
    elif v.bookings.exists():
        v.status = Vehicle.Status.REJECTED   # keep history, just hide it
        v.save()
        messages.success(request, "Listing hidden.")
    else:
        v.delete()
        messages.success(request, "Listing removed.")
    return redirect("owner")


def _owner_booking(request, pk):
    return get_object_or_404(Booking, pk=pk, vehicle__owner=request.user)


@login_required
@require_POST
def owner_handover(request, pk):
    b = _owner_booking(request, pk)
    form = HandoverForm(request.POST)
    if form.is_valid():
        _act(request, b, services.confirm_handover, "Handover confirmed. The trip is now active.",
             form.cleaned_data["pin"])
    else:
        messages.error(request, "Enter the 4-digit PIN.")
    return redirect("owner")


@login_required
@require_POST
def owner_satisfied(request, pk):
    b = _owner_booking(request, pk)
    _act(request, b, services.owner_satisfied, "Done. The deposit goes back to the renter and your payout is recorded.")
    return redirect("owner")


@login_required
def owner_damage(request, pk):
    b = _owner_booking(request, pk)
    form = DamageClaimForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        if _act(request, b, services.owner_report_damage, "Claim sent. Rydex will review it.",
                form.cleaned_data["description"], form.cleaned_data["photo"]):
            return redirect("owner")
    return render(request, "marketplace/damage_form.html", {"form": form, "booking": b})


# -------------------------------------------------------------- staff page
@staff_member_required
def manage(request):
    b = Booking.objects
    stats = {
        "booked_value": (b.exclude(status=Booking.Status.CANCELLED)
                         .aggregate(t=Sum("base_amount"), f=Sum("fee_amount"))),
        "fees": b.aggregate(t=Sum("fee_kept"))["t"] or 0,
        "held": b.filter(status__in=Booking.BLOCKING).aggregate(t=Sum("deposit_amount"))["t"] or 0,
        "claims": b.filter(status=Booking.Status.DISPUTED).count(),
        "pending": Vehicle.objects.filter(status=Vehicle.Status.PENDING).count(),
        "unverified": Profile.objects.exclude(licence_number="").filter(licence_verified=False).count(),
    }
    v = stats["booked_value"]
    stats["booked_total"] = (v["t"] or 0) + (v["f"] or 0)
    return render(request, "marketplace/manage.html", {"stats": stats})
