from django.urls import path

from . import views

app_name = "workers"

urlpatterns = [
    path("search/", views.search, name="search"),
    path("compare/", views.compare, name="compare"),
    path("<int:pk>/", views.profile, name="profile"),
    path("<int:pk>/document/", views.document, name="document"),
    path("me/edit/", views.edit_profile, name="edit_profile"),
    path("me/services/", views.my_services, name="services"),
    path("me/services/<int:pk>/update/", views.update_service, name="update_service"),
    path("me/services/<int:pk>/delete/", views.delete_service, name="delete_service"),
    path("me/verification/", views.verification, name="verification"),
]
