"""Read-only JSON endpoints (Django REST Framework)."""
from django.shortcuts import get_object_or_404
from rest_framework import permissions, serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from apps.recommendations.engine import Context, recommend
from apps.services.models import ServiceArea, ServiceCategory
from apps.trust_engine.services import breakdown
from apps.workers.models import WorkerProfile


class WorkerSummarySerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="display_name")
    url = serializers.CharField(source="get_absolute_url")
    categories = serializers.SerializerMethodField()
    areas = serializers.SerializerMethodField()

    class Meta:
        model = WorkerProfile
        fields = ["id", "name", "headline", "experience_years", "base_price", "is_available", "verification_status",
                  "trust_score", "trust_confidence", "completed_jobs", "avg_rating", "review_count", "categories",
                  "areas", "url"]

    def get_categories(self, obj):
        return [ws.category.name for ws in obj.services.all()]

    def get_areas(self, obj):
        return [link.area.name for link in obj.service_areas.all()]


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceCategory
        fields = ["id", "name", "slug", "icon", "description"]


class AreaSerializer(serializers.ModelSerializer):
    class Meta:
        model = ServiceArea
        fields = ["id", "name", "zone", "city"]


def _ctx_from_query(request):
    category = ServiceCategory.objects.filter(slug=request.query_params.get("category")).first()
    area_id = request.query_params.get("area")
    area = ServiceArea.objects.filter(pk=area_id).first() if area_id and area_id.isdigit() else None
    user = request.user if request.user.is_authenticated else None
    return Context(category=category, area=area, customer=user)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def categories(request):
    return Response(CategorySerializer(ServiceCategory.objects.filter(is_active=True), many=True).data)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def areas(request):
    return Response(AreaSerializer(ServiceArea.objects.filter(is_active=True), many=True).data)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def workers(request):
    qs = WorkerProfile.objects.listed().select_related("user").prefetch_related("services__category", "service_areas__area")
    if request.query_params.get("category"):
        qs = qs.filter(services__category__slug=request.query_params["category"])
    q = (request.query_params.get("q") or "").strip()
    if q:
        qs = qs.filter(headline__icontains=q) | qs.filter(user__first_name__icontains=q)
    return Response(WorkerSummarySerializer(qs.distinct()[:50], many=True).data)


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def worker_trust(request, pk):
    worker = get_object_or_404(WorkerProfile.objects.listed(), pk=pk)
    b = breakdown(worker)
    return Response({
        "worker": worker.pk,
        "score": float(b["score"]) if b["has_score"] else None,
        "status": "scored" if b["has_score"] else "not_enough_data",
        "confidence": b["confidence"],
        "completed_jobs": b["completed"],
        "min_jobs": b["min_jobs"],
        "components": [
            {"key": c["key"], "label": c["label"], "weight": c["weight"],
             "value": float(c["value"]) if c["value"] is not None else None, "explanation": c["explanation"]}
            for c in b["components"]
        ],
        "history": [
            {"created_at": h.created_at.isoformat(), "score": float(h.score) if h.score is not None else None,
             "trigger": h.trigger}
            for h in worker.trust_history.order_by("-created_at")[:20]
        ],
    })


@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def recommendations(request):
    ctx = _ctx_from_query(request)
    recs = recommend(ctx)
    return Response([
        {"worker": WorkerSummarySerializer(r.worker).data, "relevance": r.score, "reason": r.reason,
         "fair_discovery": r.fair_discovery,
         "factors": {k: round(v, 3) for k, v in r.factors.items()}}
        for r in recs
    ])


@api_view(["GET"])
@permission_classes([permissions.IsAuthenticated])
def my_trust_history(request):
    worker = get_object_or_404(WorkerProfile, user=request.user)
    rows = worker.trust_history.exclude(score__isnull=True).order_by("created_at")[:100]
    return Response([{"t": r.created_at.isoformat(), "score": float(r.score)} for r in rows])
