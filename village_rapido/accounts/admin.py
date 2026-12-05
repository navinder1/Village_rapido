from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("username", "email", "phone", "role", "is_active", "is_staff")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "email", "phone", "first_name")
    fieldsets = DjangoUserAdmin.fieldsets + (("Village Rapido", {"fields": ("phone", "role")}),)
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (("Village Rapido", {"fields": ("email", "phone", "role")}),)
