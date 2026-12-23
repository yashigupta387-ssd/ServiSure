from django.db.models import Count, Q
from django.shortcuts import render

from .models import ServiceArea, ServiceCategory


def categories(request):
    cats = ServiceCategory.objects.filter(is_active=True).annotate(
        provider_count=Count("worker_services__worker", filter=Q(worker_services__worker__user__is_active=True), distinct=True)
    )
    areas = ServiceArea.objects.filter(is_active=True)
    zones = {}
    for a in areas:
        zones.setdefault(a.zone, []).append(a)
    return render(request, "services/categories.html", {"categories": cats, "zones": zones})
