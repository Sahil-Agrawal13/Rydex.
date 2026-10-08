# Rydex (Django)

A peer-to-peer vehicle rental marketplace. Owners list bikes, scooties and cars; customers book by the hour or day; Rydex holds a refundable deposit and takes a 15% fee from the renter. Includes a customer/owner site and an admin portal.

## Run it on your laptop

1. Install Python 3.10+ from python.org (tick "Add Python to PATH" on Windows).
2. Open a terminal in this folder (`rydex_project`).
3. Create a virtual environment (a private box for this project's packages):

       python -m venv venv
       venv\Scripts\activate          (Windows)
       source venv/bin/activate       (Mac / Linux)

4. Install packages:

       pip install -r requirements.txt

5. Create the database tables and demo data:

       python manage.py migrate
       python manage.py seed_demo

6. Start the site:

       python manage.py runserver

7. Open http://127.0.0.1:8000

## Demo accounts

| Role  | Email               | Password  |
|-------|---------------------|-----------|
| Admin | admin@rydex.in      | admin123  |
| Owner | sourav@example.com  | demo12345 |
| Owner | priya@example.com   | demo12345 |

Admin pages: http://127.0.0.1:8000/manage/ (dashboard) and http://127.0.0.1:8000/admin/ (full admin portal).

## Where things live

| File | What it does |
|------|--------------|
| `marketplace/models.py` | Database tables: Profile, Vehicle, Booking |
| `marketplace/services.py` | Business rules: pricing, availability, deposits, refunds |
| `marketplace/views.py` | One function per page |
| `marketplace/urls.py` | Which address runs which view |
| `marketplace/forms.py` | Forms and input checks |
| `marketplace/admin.py` | The admin portal |
| `marketplace/templates/` | HTML pages (Django templates) |
| `marketplace/static/marketplace/` | `style.css` and `app.js` |
| `marketplace/tests.py` | Automatic checks of the rules |
| `rydex/settings.py` | Project settings, fee rate, deposit multiplier |

## Useful commands

    python manage.py test              # run the automatic tests
    python manage.py makemigrations    # after you change models.py
    python manage.py migrate           # apply database changes
    python manage.py createsuperuser   # make another admin

## Before going live (not done yet)

- Real payments (for example Razorpay). Payments are simulated now.
- Set `DEBUG = False`, a secret `SECRET_KEY` from an environment variable, and `ALLOWED_HOSTS`.
- Use a hosted Postgres database instead of SQLite, and external storage for uploaded photos.
- Send SMS or email notifications.
- Legal and insurance review for renting out privately owned vehicles.
