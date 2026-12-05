"""python manage.py seed_demo  -> demo admin, customer and 4 drivers around Hyderabad (for quick testing)."""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from customers.models import CustomerProfile
from drivers.models import DriverDocument, DriverProfile, Vehicle

CENTER = (17.385044, 78.486671)
DRIVERS = [  # username, name, phone, dlat, dlon, status -> expected in 5 km search? (documented in output)
    ("ravi", "Ravi Kumar", "9000000001", 0.010, 0.010, "ONLINE"),   # ~1.5 km
    ("sita", "Sita Devi", "9000000002", 0.030, -0.020, "ONLINE"),   # ~4 km
    ("mohan", "Mohan Rao", "9000000003", 0.100, 0.100, "ONLINE"),   # ~15 km (too far)
    ("anil", "Anil Reddy", "9000000004", 0.005, 0.005, "OFFLINE"),  # near but offline
]


class Command(BaseCommand):
    help = "Create demo data (passwords: Demo@12345)"

    @transaction.atomic
    def handle(self, *args, **opts):
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "admin@example.com", "Admin@12345", phone="9000000000")
        if not User.objects.filter(username="customer1").exists():
            u = User.objects.create_user("customer1", "customer1@example.com", "Demo@12345", phone="9111111111",
                                         role=User.Role.CUSTOMER, first_name="Demo Customer")
            CustomerProfile.objects.create(user=u, full_name="Demo Customer", village="Demo Village", address="Main Road")
        for username, name, phone, dlat, dlon, avail in DRIVERS:
            if User.objects.filter(username=username).exists():
                continue
            u = User.objects.create_user(username, f"{username}@example.com", "Demo@12345", phone=phone,
                                         role=User.Role.DRIVER, first_name=name)
            d = DriverProfile.objects.create(
                user=u, full_name=name, whatsapp_number=phone, village="Demo Village", address="Near Bus Stand",
                latitude=CENTER[0] + dlat, longitude=CENTER[1] + dlon, location_updated_at=timezone.now(),
                verification_status="APPROVED", availability_status=avail)
            Vehicle.objects.create(driver=d, vehicle_type="BIKE", vehicle_company="Honda", vehicle_model="Shine",
                                   registration_number=f"TS09AB{phone[-4:]}")
            DriverDocument.objects.create(driver=d, driving_licence_number=f"TS0920200{phone[-4:]}",
                                          verification_status="APPROVED")
        self.stdout.write(self.style.SUCCESS(
            "Seeded. Admin: admin / Admin@12345 | Customer: customer1 / Demo@12345 | Drivers: ravi, sita, mohan, anil / Demo@12345\n"
            f"Search from lat={CENTER[0]}, lon={CENTER[1]} -> expect Ravi (~1.5 km) then Sita (~4 km). "
            "Mohan is too far, Anil is offline."))
