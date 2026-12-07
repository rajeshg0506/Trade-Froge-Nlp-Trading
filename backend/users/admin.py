from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "is_premium", "created_at", "is_staff")
    fieldsets = UserAdmin.fieldsets + (
        ("Extra", {"fields": ("is_premium",)}),
    )