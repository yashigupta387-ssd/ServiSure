from django.contrib import admin
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from apps.accounts.notifications import notify

from .models import VerificationStatus, WorkerProfile, WorkerService, WorkerServiceArea


class WorkerServiceInline(admin.TabularInline):
    model = WorkerService
    extra = 0


class WorkerServiceAreaInline(admin.TabularInline):
    model = WorkerServiceArea
    extra = 0


@admin.register(WorkerProfile)
class WorkerProfileAdmin(admin.ModelAdmin):
    list_display = ["display_name", "headline", "verification_status", "trust_score", "trust_confidence",
                    "completed_jobs", "avg_rating", "is_available", "is_demo"]
    list_filter = ["verification_status", "is_available", "trust_confidence", "is_demo", "categories"]
    search_fields = ["user__email", "user__first_name", "user__last_name", "headline"]
    readonly_fields = ["trust_score", "trust_confidence", "completed_jobs", "avg_rating", "review_count",
                       "document_link", "created_at", "updated_at"]
    exclude = ["id_document"]
    inlines = [WorkerServiceInline, WorkerServiceAreaInline]
    actions = ["mark_verified", "mark_rejected", "recalculate_scores"]

    @admin.display(description="Verification document")
    def document_link(self, obj):
        if not obj.id_document:
            return "Not uploaded"
        return format_html('<a href="{}" target="_blank" rel="noopener">View document (admin only)</a>',
                           reverse("workers:document", args=[obj.pk]))

    @admin.action(description="Mark as verified")
    def mark_verified(self, request, queryset):
        for w in queryset:
            w.verification_status = VerificationStatus.VERIFIED
            w.save(update_fields=["verification_status", "updated_at"])
            notify(w.user, "Your profile has been verified by ServiSure.", "/worker/")

    @admin.action(description="Reject verification")
    def mark_rejected(self, request, queryset):
        for w in queryset:
            w.verification_status = VerificationStatus.REJECTED
            w.save(update_fields=["verification_status", "updated_at"])
            notify(w.user, "Your verification request was not approved. Please upload a clearer document.", "/workers/me/verification/")

    @admin.action(description="Recalculate Trust Score")
    def recalculate_scores(self, request, queryset):
        from apps.trust_engine.services import recalculate

        for w in queryset:
            recalculate(w, trigger="manual", notify_worker=False)
