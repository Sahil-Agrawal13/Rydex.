"""
Create demo data so the site is not empty.   Run:  python manage.py seed_demo
LESSON: a management command is a custom `manage.py` task you can run any time.
"""
from datetime import timedelta

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.utils import timezone

from marketplace.models import Profile, Vehicle


class Command(BaseCommand):
    help = "Create an admin, two demo owners, and six demo vehicles."

    def handle(self, *args, **options):
        admin, made = User.objects.get_or_create(
            username="admin@rydex.in",
            defaults={"email": "admin@rydex.in", "first_name": "Rydex Admin", "is_staff": True, "is_superuser": True},
        )
        if made:
            admin.set_password("admin123")   # demo only. Change before going live!
            admin.save()
        Profile.objects.get_or_create(user=admin, defaults={"city": "Bhubaneswar"})

        owners = {}
        for email, name, phone, lic in [
            ("sourav@example.com", "Sourav Das", "9000000001", "OD0220190001234"),
            ("priya@example.com", "Priya Nayak", "9000000002", "OD0220180005678"),
        ]:
            user, made = User.objects.get_or_create(username=email, defaults={"email": email, "first_name": name})
            if made:
                user.set_password("demo12345")
                user.save()
            Profile.objects.get_or_create(user=user, defaults={
                "phone": phone, "city": "Bhubaneswar", "licence_number": lic, "licence_verified": True})
            owners[email] = user

        today = timezone.localdate()
        s, p = owners["sourav@example.com"], owners["priya@example.com"]
        rows = [
            (s, "scooty", "Honda Activa 6G", "OD02 AB 1234", 350, 60, "Smooth city scooter with a helmet and boot space. Fuel is full at pickup; return with the same level."),
            (s, "bike", "Royal Enfield Classic 350", "OD02 CD 4521", 900, 150, "Good for highway rides. Two helmets included. 150 km per day included."),
            (p, "scooty", "TVS Jupiter", "OD02 EF 7788", 320, 55, "Light and easy to handle. Used mostly on weekdays, so weekends are open."),
            (p, "car", "Maruti Swift VXi", "OD02 GH 9090", 1800, 300, "Petrol hatchback, clean interior, 200 km per day included."),
            (s, "bike", "Bajaj Pulsar 150", "OD02 JK 3344", 550, 90, "Reliable commuter bike with good mileage."),
            (p, "scooty", "Suzuki Access 125", "OD02 LM 5566", 380, 65, "Comfortable seat for two. Phone holder fitted."),
        ]
        created = 0
        for owner, vtype, name, reg, day, hour, desc in rows:
            _, made = Vehicle.objects.get_or_create(
                registration=reg,
                defaults=dict(owner=owner, vehicle_type=vtype, name=name, city="Bhubaneswar",
                              price_per_day=day, price_per_hour=hour, description=desc,
                              available_from=today, available_to=today + timedelta(days=90),
                              status=Vehicle.Status.APPROVED))
            created += made
        self.stdout.write(self.style.SUCCESS(f"Demo data ready ({created} new vehicles)."))
        self.stdout.write("Admin login: admin@rydex.in / admin123")
