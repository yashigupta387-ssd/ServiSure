from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import Notification, User, UserRole


class UserRoleInline(admin.TabularInline):
    model = UserRole
    extra = 0


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "first_name", "last_name", "phone", "locality", "role_list", "is_active", "is_staff", "date_joined"]
    list_filter = ["is_active", "is_staff", "roles__role", "locality__zone"]
    search_fields = ["email", "first_name", "last_name", "phone"]
    inlines = [UserRoleInline]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "phone", "locality")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "first_name", "last_name", "password1", "password2")}),
    )
    actions = ["deactivate", "activate"]

    @admin.display(description="Roles")
    def role_list(self, obj):
        return ", ".join(r.get_role_display() for r in obj.roles.all()) or "–"

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("roles").select_related("locality")

    @admin.action(description="Deactivate selected accounts")
    def deactivate(self, request, queryset):
        queryset.exclude(pk=request.user.pk).update(is_active=False)

    @admin.action(description="Activate selected accounts")
    def activate(self, request, queryset):
        queryset.update(is_active=True)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["user", "message", "is_read", "created_at"]
    list_filter = ["is_read"]
    search_fields = ["user__email", "message"]
