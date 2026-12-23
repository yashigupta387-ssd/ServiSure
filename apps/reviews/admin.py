from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ["booking", "worker", "customer", "rating", "arrived_on_time", "price_as_agreed", "is_visible", "created_at"]
    list_filter = ["rating", "is_visible", "arrived_on_time", "price_as_agreed"]
    search_fields = ["comment", "worker__user__email", "customer__email"]
    actions = ["hide", "show"]

    def has_add_permission(self, request):
        return False  # reviews are written by customers on completed bookings only

    def _recalc(self, queryset):
        from apps.trust_engine.services import recalculate

        for worker_id in set(queryset.values_list("worker_id", flat=True)):
            recalculate(worker_id, trigger="review", notify_worker=False)

    @admin.action(description="Hide selected reviews (moderation)")
    def hide(self, request, queryset):
        queryset.update(is_visible=False)
        self._recalc(queryset)

    @admin.action(description="Show selected reviews")
    def show(self, request, queryset):
        queryset.update(is_visible=True)
        self._recalc(queryset)
