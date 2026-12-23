from django.urls import path

from . import views

app_name = "reviews"

urlpatterns = [
    path("booking/<int:booking_pk>/", views.create, name="create"),
    path("received/", views.received, name="received"),
    path("written/", views.written, name="written"),
]
