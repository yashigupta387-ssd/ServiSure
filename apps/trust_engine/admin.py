from django.contrib import admin

from .models import TrustScoreHistory


@admin.register(TrustScoreHistory)
class TrustScoreHistoryAdmin(admin.ModelAdmin):
    list_display = ["worker", "score", "confidence", "jobs_considered", "trigger", "created_at"]
    list_filter = ["trigger", "confidence"]
    search_fields = ["worker__user__email", "worker__user__first_name"]
    readonly_fields = [f.name for f in TrustScoreHistory._meta.fields]

    def has_add_permission(self, request):
        return False
