"""
FORMS

LESSON: A Django form describes the fields a user fills in AND the rules for
checking them. Django renders the HTML, checks the input, and gives you clean
Python values. Never trust data from a browser until a form has validated it.
"""
import re

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import User

from .models import Profile, Vehicle

# <input type="datetime-local"> sends values like 2026-10-09T10:00
DT_WIDGET = forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M")


class SearchForm(forms.Form):
    start = forms.DateTimeField(required=False, label="Pick-up", widget=DT_WIDGET)
    end = forms.DateTimeField(required=False, label="Return", widget=DT_WIDGET)
    vehicle_type = forms.ChoiceField(
        required=False, label="Vehicle type",
        choices=[("", "Any type")] + Vehicle.Type.choices,
    )

    def clean(self):
        data = super().clean()
        s, e = data.get("start"), data.get("end")
        if bool(s) != bool(e):
            raise forms.ValidationError("Enter both pick-up and return times, or leave both empty.")
        if s and e and e <= s:
            raise forms.ValidationError("Return time must be after pick-up.")
        return data


class BookingForm(forms.Form):
    start = forms.DateTimeField(label="Pick-up", widget=DT_WIDGET)
    end = forms.DateTimeField(label="Return", widget=DT_WIDGET)
    licence_number = forms.CharField(
        required=False, max_length=30, label="Driving licence number",
        help_text="Needed once. Rydex checks it before you collect the vehicle.",
    )

    def __init__(self, *args, profile=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.profile = profile
        # Only ask for the licence if we do not have it yet.
        if profile is None or profile.licence_number:
            del self.fields["licence_number"]

    def clean_licence_number(self):
        value = self.cleaned_data["licence_number"].strip()
        if len(value) < 6:
            raise forms.ValidationError("Enter your driving licence number to continue.")
        return value


class EmailLoginForm(AuthenticationForm):
    username = forms.CharField(label="Email", widget=forms.EmailInput(attrs={"autofocus": True}))

    def clean_username(self):
        return self.cleaned_data["username"].strip().lower()


class RegisterForm(forms.Form):
    full_name = forms.CharField(max_length=100)
    email = forms.EmailField()
    phone = forms.CharField(max_length=10, label="Mobile number")
    city = forms.CharField(max_length=60, initial="Bhubaneswar")
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput, help_text="At least 8 characters.")
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput)

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(username=email).exists():
            raise forms.ValidationError("An account with this email already exists. Log in instead.")
        return email

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if not re.fullmatch(r"[0-9]{10}", phone):
            raise forms.ValidationError("Enter a 10-digit mobile number.")
        return phone

    def clean(self):
        data = super().clean()
        p1, p2 = data.get("password1"), data.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords do not match.")
        elif p1:
            try:
                password_validation.validate_password(p1)
            except forms.ValidationError as err:
                self.add_error("password1", err)
        return data

    def save(self):
        d = self.cleaned_data
        user = User.objects.create_user(
            username=d["email"], email=d["email"], password=d["password1"], first_name=d["full_name"],
        )
        Profile.objects.create(user=user, phone=d["phone"], city=d["city"])
        return user


class VehicleForm(forms.ModelForm):
    """A ModelForm builds itself from the Vehicle model: fewer lines, fewer bugs."""

    class Meta:
        model = Vehicle
        fields = [
            "vehicle_type", "name", "registration", "city", "price_per_day",
            "price_per_hour", "available_from", "available_to", "description", "photo",
        ]
        widgets = {
            "available_from": forms.DateInput(attrs={"type": "date"}),
            "available_to": forms.DateInput(attrs={"type": "date"}),
            "description": forms.Textarea(attrs={"rows": 4, "placeholder": "Helmets included, fuel policy, kilometre limit"}),
        }

    def clean_registration(self):
        return self.cleaned_data["registration"].strip().upper()

    def clean(self):
        data = super().clean()
        a, b = data.get("available_from"), data.get("available_to")
        if a and b and b < a:
            self.add_error("available_to", "The end date must be on or after the start date.")
        return data


class HandoverForm(forms.Form):
    pin = forms.CharField(min_length=4, max_length=4, label="Renter's PIN")


class DamageClaimForm(forms.Form):
    description = forms.CharField(
        widget=forms.Textarea(attrs={"rows": 4, "placeholder": "e.g. Left mirror broken, scratch on the fuel tank"}),
        label="What is damaged?",
    )
    photo = forms.ImageField(label="Photo of the damage")


class RatingForm(forms.Form):
    rating = forms.IntegerField(min_value=1, max_value=5)
