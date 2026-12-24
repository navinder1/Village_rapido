# Village Rapido – Local Bike Taxi Booking (Django)

Django + Django templates + Bootstrap 5 (CDN) + SQLite/PostgreSQL. No maps, no pricing/payments.

## Run
    python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py createsuperuser      # this account is the ADMIN (asks for email + mobile too)
    python manage.py runserver

Optional demo data: `python manage.py seed_demo`
(admin / Admin@12345 ; customer1, ravi, sita, mohan, anil / Demo@12345).
Open http://127.0.0.1:8000 . Browser GPS needs `localhost` or HTTPS.

| Role     | Register                                      | Login                                      |
|----------|-----------------------------------------------|--------------------------------------------|
| Customer | /accounts/customer/register/ (email OTP)      | /accounts/customer/login/ (email OTP)       |
| Driver   | /accounts/driver/register/ (email OTP)        | /accounts/driver/login/ (email OTP)         |
| Admin    | createsuperuser or create staff in Django     | /accounts/admin/login/ (email OTP; /manage/) |

Customer and driver registration verifies the email before collecting profile details. Choose Customer or Driver on the registration form; OTP verification enables that portal for the email. The same email can use both customer and driver portals after verifying each registration. Customers and drivers then land on the homepage. It shows **Add Profile** until their role-specific details are complete, then **Update Profile** links to the existing profile editor. Driver profile setup still requires the vehicle and document information and remains pending admin approval. Admin accounts cannot be registered publicly; only active staff/superuser accounts can use the admin OTP login. New customer/driver accounts use passwordless email OTP login.

## SMTP email setup
Set these environment variables before running the app or add them to the hosting provider's environment settings. Do not commit SMTP credentials:

| Variable | Example | Notes |
|----------|---------|-------|
| EMAIL_HOST | smtp.gmail.com | SMTP server for your email provider |
| EMAIL_PORT | 587 | Usually 587 for TLS |
| EMAIL_HOST_USER | your sender address | Authenticated sender account |
| EMAIL_HOST_PASSWORD | provider app password | Keep this secret |
| EMAIL_USE_TLS | 1 | Set to 0 if your provider requires SSL instead |
| EMAIL_USE_SSL | 0 | Set to 1 only when using SSL (commonly port 465) |
| DEFAULT_FROM_EMAIL | your sender address | Must be accepted by your SMTP provider |

OTP codes expire after 5 minutes, are limited to 5 verification attempts, and can be resent once per email every 60 seconds per browser session. Configure a real SMTP provider for local use and production; Django tests use an in-memory email backend.

## Automated tests
    python manage.py test
Tests cover OTP verification, role-specific login, registration/profile creation, OTP cooldown/expiry/attempt limits, driver approval workflow, role access, private documents, and upload validation.

## Manual test flow
1. Register or log in as a customer or driver using email OTP. On the homepage, use **Add Profile** to complete your details; driver setup requires photos, licence, and RC. The driver is **Pending**, cannot go online, and is not searchable.
2. Admin login -> Pending drivers -> open driver -> view documents -> Approve (or Reject with a reason; driver sees it).
3. After approval, the driver opens the dashboard and selects **Go online**.
4. Customer dashboard -> allow GPS (or type coordinates, e.g. 17.385044 / 78.486671) -> drivers within 5 km, nearest first, Call / WhatsApp buttons.
5. Driver edits vehicle or documents -> status back to **Pending** and driver goes **Offline** until re-approved. Contact/location edits do not.
6. Admin: search/filter drivers, activate/deactivate, block/unblock drivers and customers.

## Notes
- Licence/RC/insurance files live in `private_media/` (outside MEDIA_ROOT) and are served only by `drivers:document_file` to the owner driver or admin/staff.
- Uploads: images <= 2 MB (jpg/png/webp), documents <= 5 MB (pdf/jpg/png); extension AND file signature are checked.
- Mobile: 10-digit Indian format. WhatsApp link is https://wa.me/91<number> (change DEFAULT_COUNTRY_CODE in settings).
- MySQL: pip install mysqlclient, set DB_ENGINE=mysql DB_NAME DB_USER DB_PASSWORD DB_HOST, then migrate.
- Production: DJANGO_DEBUG=0, DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS, and SMTP environment variables; run collectstatic.
