from django.urls import path

from . import api

app_name = "api"

urlpatterns = [
    path("categories/", api.categories, name="categories"),
    path("areas/", api.areas, name="areas"),
    path("workers/", api.workers, name="workers"),
    path("workers/<int:pk>/trust/", api.worker_trust, name="worker_trust"),
    path("recommendations/", api.recommendations, name="recommendations"),
    path("me/trust-history/", api.my_trust_history, name="my_trust_history"),
]
