# Village Rapido – Local Bike Taxi Booking (Django)

Django + Django templates + Bootstrap 5 (CDN) + SQLite (MySQL-compatible). No maps, no pricing/payments.

## Run
    python -m venv venv && source venv/bin/activate      # Windows: venv\Scripts\activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py createsuperuser      # this account is the ADMIN (asks for email + mobile too)
    python manage.py runserver

Optional demo data: `python manage.py seed_demo`
(admin / Admin@12345 ; customer1, ravi, sita, mohan, anil / Demo@12345).
Open http://127.0.0.1:8000 . Browser GPS needs `localhost` or HTTPS.

| Role     | Register                       | Login                                      |
|----------|--------------------------------|--------------------------------------------|
| Customer | /accounts/customer/register/   | /accounts/customer/login/                  |
| Driver   | /accounts/driver/register/     | /accounts/driver/login/                    |
| Admin    | createsuperuser                | /accounts/admin/login/  (panel: /manage/)  |

## Automated tests
    python manage.py test
12 tests: Haversine, 5 km search rules, approval workflow, re-verification, role access,
private documents, upload validation.

## Manual test flow
1. Register a customer and a driver (photos, licence, RC). Driver is **Pending**, cannot go online, is not searchable.
2. Admin login -> Pending drivers -> open driver -> view documents -> Approve (or Reject with a reason; driver sees it).
3. Driver login -> **Go online**.
4. Customer dashboard -> allow GPS (or type coordinates, e.g. 17.385044 / 78.486671) -> drivers within 5 km, nearest first, Call / WhatsApp buttons.
5. Driver edits vehicle or documents -> status back to **Pending** and driver goes **Offline** until re-approved. Contact/location edits do not.
6. Admin: search/filter drivers, activate/deactivate, block/unblock drivers and customers.

## Notes
- Licence/RC/insurance files live in `private_media/` (outside MEDIA_ROOT) and are served only by `drivers:document_file` to the owner driver or admin/staff.
- Uploads: images <= 2 MB (jpg/png/webp), documents <= 5 MB (pdf/jpg/png); extension AND file signature are checked.
- Mobile: 10-digit Indian format. WhatsApp link is https://wa.me/91<number> (change DEFAULT_COUNTRY_CODE in settings).
- MySQL: pip install mysqlclient, set DB_ENGINE=mysql DB_NAME DB_USER DB_PASSWORD DB_HOST, then migrate.
- Production: DJANGO_DEBUG=0, DJANGO_SECRET_KEY, DJANGO_ALLOWED_HOSTS; serve /media/ and static via nginx; run collectstatic.
