from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("trust-score/", views.trust_explained, name="trust_explained"),
    path("dashboard/", views.customer, name="customer"),
    path("worker/", views.worker, name="worker"),
    path("worker/availability/", views.toggle_availability, name="toggle_availability"),
    path("admin-dashboard/", views.admin, name="admin"),
    path("admin-dashboard/complaints/", views.admin_complaints, name="admin_complaints"),
    path("admin-dashboard/complaints/<int:pk>/", views.admin_complaint, name="admin_complaint"),
    path("admin-dashboard/verification/<int:pk>/", views.verification_decision, name="verification_decision"),
]
