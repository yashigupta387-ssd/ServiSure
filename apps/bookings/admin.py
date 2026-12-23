from django.contrib import admin

from .models import Booking, BookingEvent


class BookingEventInline(admin.TabularInline):
    model = BookingEvent
    extra = 0
    can_delete = False
    readonly_fields = ["from_status", "to_status", "actor", "note", "created_at"]

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ["reference", "customer", "worker", "category", "area", "scheduled_at", "status", "quoted_price", "final_price"]
    list_filter = ["status", "category", "area__zone", "is_demo"]
    search_fields = ["customer__email", "worker__user__email", "worker__user__first_name", "description"]
    date_hierarchy = "scheduled_at"
    inlines = [BookingEventInline]
    # Status changes must go through the state machine (apps.bookings.transitions), not raw edits.
    readonly_fields = ["status", "cancelled_by", "created_at", "accepted_at", "started_at", "completed_at", "closed_at"]
    list_select_related = ["customer", "worker__user", "category", "area"]


@admin.register(BookingEvent)
class BookingEventAdmin(admin.ModelAdmin):
    list_display = ["booking", "from_status", "to_status", "actor", "created_at"]
    list_filter = ["to_status"]
