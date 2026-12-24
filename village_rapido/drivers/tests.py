import io
import re
import time

from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from PIL import Image

from accounts.models import User
from customers.models import CustomerProfile
from drivers.distance import find_nearby_drivers, haversine_km
from drivers.models import DriverDocument, DriverProfile, Vehicle

PW = "Str0ng!Pass#2026"
HYD = (17.385044, 78.486671)


def img(name="a.png"):
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "green").save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def pdf(name="d.pdf"):
    return SimpleUploadedFile(name, b"%PDF-1.4 test document", content_type="application/pdf")


def latest_otp():
    match = re.search(r"(?<!\d)\d{6}(?!\d)", mail.outbox[-1].body)
    if not match:
        raise AssertionError("No 6-digit OTP was found in the latest test email.")
    return match.group()


def verify_email_otp(client, role, email, purpose="login"):
    client.post(reverse(f"accounts:{role}_{purpose}"), {"email": email})
    return client.post(
        reverse(f"accounts:{role}_verify_otp"),
        {"otp": latest_otp()},
    )


def register_with_email_otp(client, role, data):
    verify_email_otp(client, role, data["email"], purpose="register")
    profile_url = "customers:profile" if role == "customer" else "accounts:driver_register"
    return client.post(reverse(profile_url), data)


def make_driver(username, phone, dlat=0.0, dlon=0.0, status="APPROVED", avail="ONLINE", reg=None):
    u = User.objects.create_user(username, f"{username}@x.com", PW, phone=phone, role="DRIVER", first_name=username)
    d = DriverProfile.objects.create(user=u, full_name=username, whatsapp_number=phone, village="V", address="A",
                                     latitude=HYD[0] + dlat, longitude=HYD[1] + dlon,
                                     verification_status=status, availability_status=avail)
    Vehicle.objects.create(driver=d, vehicle_type="BIKE", vehicle_company="Honda", vehicle_model="Shine",
                           registration_number=reg or f"TS09AB{phone[-4:]}")
    DriverDocument.objects.create(driver=d, driving_licence_number=f"DL{phone}", verification_status=status)
    return d


def driver_payload(**over):
    data = dict(
        full_name="New Driver", email="nd@x.com", phone="9876543210", whatsapp_number="9876543210",
        village="Vill", address="Some address", vehicle_type="BIKE",
        vehicle_company="Hero", vehicle_model="Splendor", registration_number="ts 09 ab 4321",
        driving_licence_number="TS0920201234567", latitude="17.385", longitude="78.486",
        profile_image=img("p.png"), vehicle_photo=img("v.png"), driving_licence_image=pdf("l.pdf"), rc_document=pdf("rc.pdf"),
    )
    data.update(over)
    return data


class HaversineTests(TestCase):
    def test_zero_and_known(self):
        self.assertAlmostEqual(haversine_km(10, 10, 10, 10), 0, places=6)
        self.assertAlmostEqual(haversine_km(0, 0, 1, 0), 111.19, delta=0.2)

    def test_search_filters_and_sorts(self):
        near = make_driver("near", "9000000001", 0.02, 0)      # ~2.2 km
        close = make_driver("close", "9000000002", 0.005, 0)   # ~0.55 km
        make_driver("far", "9000000003", 0.1, 0)               # ~11 km
        make_driver("offline", "9000000004", 0.001, 0, avail="OFFLINE")
        make_driver("pending", "9000000005", 0.001, 0, status="PENDING")
        make_driver("rejected", "9000000006", 0.001, 0, status="REJECTED")
        blocked = make_driver("blocked", "9000000007", 0.001, 0)
        blocked.user.is_active = False
        blocked.user.save()
        disabled = make_driver("disabled", "9000000008", 0.001, 0)
        disabled.is_enabled = False
        disabled.save()
        res = find_nearby_drivers(*HYD)
        self.assertEqual([d.full_name for d in res], ["close", "near"])
        self.assertTrue(res[0].distance_km < res[1].distance_km <= 5)


class WorkflowTests(TestCase):
    def test_registration_role_selection_controls_otp_and_account_role(self):
        response = self.client.get(reverse("accounts:driver_register"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].initial["role"], User.Role.DRIVER)
        self.assertIn("role", response.context["form"].fields)

        response = self.client.post(
            reverse("accounts:driver_register"),
            {"email": "selected-customer@example.com", "role": User.Role.CUSTOMER},
        )
        self.assertRedirects(
            response,
            reverse("accounts:customer_verify_otp"),
            fetch_redirect_response=False,
        )
        self.assertEqual(
            self.client.session["email_otp_state"]["role"],
            User.Role.CUSTOMER,
        )

        response = self.client.post(
            reverse("accounts:customer_verify_otp"),
            {"otp": latest_otp()},
        )
        self.assertRedirects(response, reverse("customers:dashboard"))
        self.assertEqual(
            User.objects.get(email="selected-customer@example.com").role,
            User.Role.CUSTOMER,
        )

    def test_customer_registration_enables_portal_for_existing_driver_email(self):
        user = User.objects.create_user(
            username="existing-driver",
            email="existing@example.com",
            password=None,
            phone=None,
            role=User.Role.DRIVER,
        )
        response = self.client.post(
            reverse("accounts:customer_register"),
            {"email": user.email, "role": User.Role.CUSTOMER},
        )
        self.assertRedirects(
            response,
            reverse("accounts:customer_verify_otp"),
            fetch_redirect_response=False,
        )
        response = self.client.post(
            reverse("accounts:customer_verify_otp"),
            {"otp": latest_otp()},
        )
        self.assertRedirects(response, reverse("customers:dashboard"))

        user.refresh_from_db()
        self.assertEqual(user.role, User.Role.DRIVER)
        self.assertTrue(user.has_role(User.Role.CUSTOMER))
        self.assertTrue(user.has_role(User.Role.DRIVER))
        self.assertEqual(
            self.client.session["active_portal_role"],
            User.Role.CUSTOMER,
        )
        self.assertEqual(self.client.get(reverse("accounts:driver_register")).status_code, 200)
        self.assertEqual(self.client.get(reverse("customers:profile")).status_code, 200)

    def test_customer_otp_login_enables_portal_for_existing_driver_email(self):
        user = User.objects.create_user(
            username="driver-login",
            email="driver-login@example.com",
            password=None,
            phone=None,
            role=User.Role.DRIVER,
        )
        response = verify_email_otp(
            self.client,
            "customer",
            user.email,
        )
        self.assertRedirects(response, reverse("customers:dashboard"))
        user.refresh_from_db()
        self.assertTrue(user.has_role(User.Role.CUSTOMER))

    def test_new_otp_account_opens_role_page_and_adds_profile(self):
        response = verify_email_otp(
            self.client,
            "customer",
            "first-customer@example.com",
            purpose="register",
        )
        self.assertRedirects(response, reverse("customers:dashboard"))
        user = User.objects.get(email="first-customer@example.com")
        self.assertEqual(user.role, User.Role.CUSTOMER)
        self.assertIsNone(user.phone)
        self.assertContains(self.client.get(reverse("home")), "Add Profile")

        response = self.client.post(reverse("customers:profile"), {
            "full_name": "First Customer",
            "email": "unverified@example.com",
            "phone": "9567890123",
            "village": "Village",
            "address": "Customer address",
        })
        self.assertRedirects(response, reverse("home"))
        user.refresh_from_db()
        self.assertEqual(user.email, "first-customer@example.com")
        self.assertContains(self.client.get(reverse("home")), "Update Profile")

        self.client.post(reverse("accounts:logout"))
        response = verify_email_otp(
            self.client,
            "driver",
            "first-driver@example.com",
            purpose="register",
        )
        self.assertRedirects(response, reverse("accounts:driver_register"))
        driver_user = User.objects.get(email="first-driver@example.com")
        self.assertEqual(driver_user.role, User.Role.DRIVER)
        self.assertIsNone(driver_user.phone)
        self.assertContains(self.client.get(reverse("home")), "Add Profile")

    def test_full_workflow(self):
        # Customer verifies their email, creates a profile, and is logged in.
        r = register_with_email_otp(self.client, "customer", dict(
            full_name="Cust", email="c@x.com", phone="9123456780",
            village="V", address="Addr"))
        self.assertRedirects(r, reverse("home"))
        self.assertTrue(CustomerProfile.objects.filter(user__email="c@x.com").exists())
        self.assertFalse(User.objects.get(email="c@x.com").has_usable_password())
        self.client.post(reverse("accounts:logout"))

        # Driver verifies their email, submits a profile, and starts pending review.
        r = register_with_email_otp(self.client, "driver", driver_payload())
        self.assertRedirects(r, reverse("home"))
        drv = DriverProfile.objects.get(user__email="nd@x.com")
        self.assertFalse(drv.user.has_usable_password())
        self.assertEqual(drv.verification_status, "PENDING")
        self.assertEqual(drv.vehicle.registration_number, "TS09AB4321")
        self.assertEqual(find_nearby_drivers(*HYD), [])

        # pending driver cannot go online
        self.client.post(reverse("drivers:toggle_availability"))
        drv.refresh_from_db()
        self.assertEqual(drv.availability_status, "OFFLINE")
        self.client.post(reverse("accounts:logout"))

        # admin approves
        User.objects.create_superuser("boss", "boss@x.com", PW, phone="9000099999")
        self.assertRedirects(
            verify_email_otp(self.client, "admin", "boss@x.com"),
            reverse("adminpanel:dashboard"),
        )
        self.assertEqual(self.client.get(reverse("adminpanel:dashboard")).status_code, 200)
        r = self.client.post(reverse("adminpanel:driver_action", args=[drv.pk]), {"action": "reject", "remarks": ""})
        drv.refresh_from_db()
        self.assertEqual(drv.verification_status, "PENDING")  # reason required
        self.client.post(reverse("adminpanel:driver_action", args=[drv.pk]), {"action": "reject", "remarks": "Blurry licence"})
        drv.refresh_from_db()
        self.assertEqual((drv.verification_status, drv.rejection_reason), ("REJECTED", "Blurry licence"))
        self.client.post(reverse("adminpanel:driver_action", args=[drv.pk]), {"action": "approve", "remarks": "ok"})
        drv.refresh_from_db()
        self.assertEqual(drv.verification_status, "APPROVED")
        self.assertEqual(self.client.get(reverse("adminpanel:driver_details", args=[drv.pk])).status_code, 200)
        doc = drv.current_document
        self.assertEqual(self.client.get(reverse("drivers:document_file", args=[doc.pk, "licence"])).status_code, 200)
        self.client.post(reverse("accounts:logout"))

        # driver goes online
        self.assertRedirects(
            verify_email_otp(self.client, "driver", "nd@x.com"),
            reverse("drivers:dashboard"),
        )
        self.client.post(reverse("drivers:toggle_availability"))
        drv.refresh_from_db()
        self.assertEqual(drv.availability_status, "ONLINE")
        self.client.post(reverse("accounts:logout"))

        # customer sees the driver with call + whatsapp links
        self.assertRedirects(
            verify_email_otp(self.client, "customer", "c@x.com"),
            reverse("customers:dashboard"),
        )
        r = self.client.get(reverse("customers:dashboard"), {"latitude": 17.386, "longitude": 78.487})
        self.assertContains(r, "New Driver")
        self.assertContains(r, 'href="tel:9876543210"')
        self.assertContains(r, "https://wa.me/919876543210")
        r = self.client.get(reverse("customers:nearby_drivers"), {"latitude": 17.9, "longitude": 78.9})
        self.assertNotContains(r, "New Driver")
        self.assertEqual(self.client.get(reverse("customers:driver_details", args=[drv.pk])).status_code, 200)
        self.client.post(reverse("accounts:logout"))

        # driver edits vehicle -> pending + offline; personal edit doesn't
        self.assertRedirects(
            verify_email_otp(self.client, "driver", "nd@x.com"),
            reverse("drivers:dashboard"),
        )
        r = self.client.post(reverse("drivers:edit_profile"), dict(
            full_name="New Driver", email="attacker@example.com", phone="9876543210", whatsapp_number="9876543211",
            village="Vill", address="Some address", latitude="17.385", longitude="78.486"))
        drv.refresh_from_db()
        self.assertEqual((drv.verification_status, drv.availability_status), ("APPROVED", "ONLINE"))
        self.assertEqual(drv.whatsapp_number, "9876543211")
        self.assertEqual(drv.user.email, "nd@x.com")
        self.client.post(reverse("drivers:vehicle_details"), dict(
            vehicle_type="BIKE", vehicle_company="Hero", vehicle_model="Passion", registration_number="TS09AB4321"))
        drv.refresh_from_db()
        self.assertEqual((drv.verification_status, drv.availability_status), ("PENDING", "OFFLINE"))
        self.assertEqual(drv.vehicle.vehicle_model, "Passion")
        # re-approve then change doc
        drv.verification_status = "APPROVED"
        drv.save()
        self.client.post(reverse("drivers:documents"), dict(driving_licence_number="TS0920201234567", rc_document=pdf("new.pdf")))
        drv.refresh_from_db()
        self.assertEqual(drv.verification_status, "PENDING")
        self.assertEqual(drv.current_document.verification_status, "PENDING")
        # unchanged resubmission does not reset
        drv.verification_status = "APPROVED"
        drv.save()
        self.client.post(reverse("drivers:documents"), dict(driving_licence_number="ts0920201234567"))
        drv.refresh_from_db()
        self.assertEqual(drv.verification_status, "APPROVED")

    def test_rejects_bad_uploads(self):
        bad = SimpleUploadedFile("evil.exe", b"MZ....", content_type="application/octet-stream")
        fake = SimpleUploadedFile("fake.pdf", b"<html>not pdf</html>", content_type="application/pdf")
        r = register_with_email_otp(
            self.client,
            "driver",
            driver_payload(rc_document=bad, driving_licence_image=fake),
        )
        self.assertEqual(r.status_code, 200)
        user = User.objects.get(email="nd@x.com")
        self.assertFalse(DriverProfile.objects.filter(user=user).exists())
        self.assertContains(r, "Unsupported file type")
        self.assertContains(r, "does not match its extension")

    def test_register_validation(self):
        r = register_with_email_otp(
            self.client,
            "driver",
            driver_payload(phone="12345"),
        )
        self.assertContains(r, "valid 10-digit")


class AccessControlTests(TestCase):
    def setUp(self):
        self.cust = User.objects.create_user("cu", "cu@x.com", PW, phone="9111111111", role="CUSTOMER")
        CustomerProfile.objects.create(user=self.cust, full_name="cu", village="v", address="a")
        self.drv = make_driver("dr", "9222222222")
        self.other = make_driver("dr2", "9333333333")
        self.admin = User.objects.create_superuser("ad", "ad@x.com", PW, phone="9444444444")

    def test_anonymous_redirected(self):
        for name in ("customers:dashboard", "drivers:dashboard", "adminpanel:dashboard"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 302)

    def test_cross_role_forbidden(self):
        self.client.force_login(self.cust)
        self.assertEqual(self.client.get(reverse("drivers:dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("adminpanel:dashboard")).status_code, 403)
        self.client.force_login(self.drv.user)
        self.assertEqual(self.client.get(reverse("customers:dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("adminpanel:dashboard")).status_code, 403)
        self.assertEqual(self.client.post(reverse("adminpanel:driver_action", args=[self.drv.pk]), {"action": "approve"}).status_code, 403)

    def test_documents_private(self):
        doc = self.drv.current_document
        doc.driving_licence_image.save("x.pdf", pdf(), save=True)
        url = reverse("drivers:document_file", args=[doc.pk, "licence"])
        self.assertEqual(self.client.get(url).status_code, 302)           # anonymous
        self.client.force_login(self.cust)
        self.assertEqual(self.client.get(url).status_code, 403)           # customer
        self.client.force_login(self.other.user)
        self.assertEqual(self.client.get(url).status_code, 403)           # other driver
        self.client.force_login(self.drv.user)
        self.assertEqual(self.client.get(url).status_code, 200)           # owner
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 200)           # admin

    def test_otp_enables_another_portal_and_blocked_accounts_stay_blocked(self):
        r = verify_email_otp(self.client, "driver", self.cust.email)
        self.assertRedirects(r, reverse("accounts:driver_register"), fetch_redirect_response=False)
        self.cust.refresh_from_db()
        self.assertTrue(self.cust.has_role(User.Role.DRIVER))
        self.client.post(reverse("accounts:logout"))
        previous_email_count = len(mail.outbox)
        response = self.client.post(
            reverse("accounts:admin_login"),
            {"email": self.drv.user.email},
        )
        self.assertRedirects(
            response,
            reverse("accounts:admin_verify_otp"),
            fetch_redirect_response=False,
        )
        self.assertEqual(len(mail.outbox), previous_email_count)
        session = self.client.session
        cooldowns = session.get("email_otp_last_sent_at", {})
        cooldowns.pop(self.cust.email, None)
        session["email_otp_last_sent_at"] = cooldowns
        session.save()
        self.cust.is_active = False
        self.cust.save()
        r = verify_email_otp(self.client, "customer", self.cust.email)
        self.assertRedirects(r, reverse("accounts:customer_login"), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("accounts:customer_login")), "blocked")

    def test_otp_expiry_resend_cooldown_and_attempt_limit(self):
        response = self.client.post(
            reverse("accounts:customer_login"),
            {"email": self.cust.email},
        )
        self.assertRedirects(
            response,
            reverse("accounts:customer_verify_otp"),
            fetch_redirect_response=False,
        )
        original_code = latest_otp()
        wrong_code = "000000" if original_code != "000000" else "000001"

        response = self.client.post(
            reverse("accounts:customer_verify_otp"),
            {"otp": wrong_code},
        )
        self.assertContains(response, "Incorrect verification code")

        session = self.client.session
        state = session["email_otp_state"]
        state["expires_at"] = time.time() - 1
        session["email_otp_state"] = state
        session.save()
        response = self.client.post(
            reverse("accounts:customer_verify_otp"),
            {"otp": original_code},
        )
        self.assertContains(response, "That code has expired")

        sent_count = len(mail.outbox)
        response = self.client.post(
            reverse("accounts:customer_verify_otp"),
            {"action": "resend"},
        )
        self.assertContains(response, "Please wait")
        self.assertEqual(len(mail.outbox), sent_count)

        session = self.client.session
        cooldowns = session["email_otp_last_sent_at"]
        cooldowns[self.cust.email] = time.time() - 61
        session["email_otp_last_sent_at"] = cooldowns
        session.save()
        response = self.client.post(
            reverse("accounts:customer_verify_otp"),
            {"action": "resend"},
        )
        self.assertRedirects(
            response,
            reverse("accounts:customer_verify_otp"),
            fetch_redirect_response=False,
        )
        self.assertEqual(len(mail.outbox), sent_count + 1)

        new_code = latest_otp()
        wrong_code = "000000" if new_code != "000000" else "000001"
        for attempt in range(5):
            response = self.client.post(
                reverse("accounts:customer_verify_otp"),
                {"otp": wrong_code},
            )
        self.assertRedirects(
            response,
            reverse("accounts:customer_login"),
            fetch_redirect_response=False,
        )
        self.assertNotIn("email_otp_state", self.client.session)

    def test_role_logins_redirect_to_role_specific_pages(self):
        portal_logins = (
            ("customer", "cu@x.com", "customers:dashboard"),
            ("driver", "dr@x.com", "drivers:dashboard"),
            ("admin", "ad@x.com", "adminpanel:dashboard"),
        )
        for role, email, dashboard_name in portal_logins:
            self.client.logout()
            response = verify_email_otp(self.client, role, email)
            self.assertRedirects(
                response,
                reverse(dashboard_name),
                fetch_redirect_response=False,
            )

    def test_home_adds_or_updates_role_profile(self):
        self.client.force_login(self.cust)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Update Profile")
        self.assertContains(response, reverse("customers:profile"))

        self.cust.customer_profile.delete()
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Add Profile")
        self.assertContains(response, reverse("customers:profile"))
        response = self.client.post(reverse("customers:profile"), {
            "full_name": "Customer One",
            "email": "changed@example.com",
            "phone": self.cust.phone,
            "village": "Village",
            "address": "Customer address",
        })
        self.assertRedirects(response, reverse("home"))
        self.cust.refresh_from_db()
        self.assertEqual(self.cust.email, "cu@x.com")
        self.assertContains(self.client.get(reverse("home")), "Update Profile")

        document = self.drv.current_document
        document.driving_licence_image.save("complete-licence.pdf", pdf(), save=True)
        document.rc_document.save("complete-rc.pdf", pdf("complete-rc.pdf"), save=True)
        self.drv.vehicle.vehicle_photo.save("complete-vehicle.png", img("complete-vehicle.png"), save=True)
        self.drv.profile_image.save("complete-profile.png", img("complete-profile.png"), save=True)
        self.client.force_login(self.drv.user)
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Update Profile")
        self.assertContains(response, reverse("drivers:edit_profile"))
        self.drv.delete()
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Add Profile")
        self.assertContains(response, reverse("accounts:driver_register"))
        response = self.client.get(reverse("accounts:driver_register"))
        self.assertEqual(response.status_code, 200)

        response = self.client.post(
            reverse("accounts:driver_register"),
            driver_payload(email="changed@example.com"),
        )
        self.assertRedirects(response, reverse("home"))
        recovered_driver = DriverProfile.objects.get(user=self.drv.user)
        self.assertEqual(recovered_driver.user.email, "dr@x.com")
        self.assertEqual(recovered_driver.verification_status, "PENDING")
        self.assertContains(self.client.get(reverse("home")), "Update Profile")

    def test_admin_block_unblock_and_search(self):
        self.client.force_login(self.admin)
        self.client.post(reverse("adminpanel:customer_toggle_block", args=[self.cust.pk]))
        self.cust.refresh_from_db()
        self.assertFalse(self.cust.is_active)
        self.client.post(reverse("adminpanel:driver_action", args=[self.drv.pk]), {"action": "block"})
        self.drv.refresh_from_db()
        self.assertFalse(self.drv.user.is_active)
        self.assertEqual(self.drv.availability_status, "OFFLINE")
        r = self.client.get(reverse("adminpanel:drivers"), {"q": "dr2", "status": "APPROVED"})
        self.assertContains(r, "dr2")
        r = self.client.get(reverse("adminpanel:drivers"), {"q": "9222222222"})
        self.assertContains(r, "9222222222")
        self.assertEqual(self.client.get(reverse("adminpanel:customers")).status_code, 200)
        self.assertEqual(self.client.get(reverse("adminpanel:pending_drivers")).status_code, 200)

    def test_role_cannot_be_changed_via_profile(self):
        self.client.force_login(self.cust)
        self.client.post(reverse("customers:profile"), dict(full_name="x", email="attacker@example.com", phone="9111111111",
                                                            village="v", address="a", role="ADMIN", is_staff="on"))
        self.cust.refresh_from_db()
        self.assertEqual(self.cust.role, "CUSTOMER")
        self.assertEqual(self.cust.email, "cu@x.com")
        self.assertFalse(self.cust.is_staff)

    def test_pages_render(self):
        self.client.force_login(self.drv.user)
        for n in ("drivers:dashboard", "drivers:profile", "drivers:edit_profile", "drivers:vehicle_details", "drivers:documents"):
            self.assertEqual(self.client.get(reverse(n)).status_code, 200, n)
        self.client.force_login(self.cust)
        for n in ("customers:dashboard", "customers:nearby_drivers", "customers:profile"):
            self.assertEqual(self.client.get(reverse(n)).status_code, 200, n)
        self.assertEqual(self.client.get(reverse("home")).status_code, 200)
