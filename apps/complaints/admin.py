from django.contrib import admin, messages

from .models import Complaint, ComplaintStatus
from .services import ComplaintError, update_status


@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ["id", "booking", "raised_by", "complaint_type", "status", "created_at", "resolved_at"]
    list_filter = ["status", "complaint_type"]
    search_fields = ["description", "raised_by__email"]
    readonly_fields = ["status", "resolved_by", "resolved_at", "created_at", "updated_at"]
    actions = ["mark_under_review", "uphold", "dismiss"]

    def _move(self, request, queryset, status):
        for c in queryset:
            try:
                update_status(c.pk, status, request.user)
            except ComplaintError as exc:
                self.message_user(request, f"#{c.pk}: {exc}", messages.WARNING)

    @admin.action(description="Mark as under review")
    def mark_under_review(self, request, queryset):
        self._move(request, queryset, ComplaintStatus.UNDER_REVIEW)

    @admin.action(description="Uphold (counts in Trust Score)")
    def uphold(self, request, queryset):
        self._move(request, queryset, ComplaintStatus.UPHELD)

    @admin.action(description="Dismiss")
    def dismiss(self, request, queryset):
        self._move(request, queryset, ComplaintStatus.DISMISSED)
