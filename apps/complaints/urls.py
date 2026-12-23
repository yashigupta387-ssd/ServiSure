from django.urls import path

from . import views

app_name = "complaints"

urlpatterns = [
    path("", views.my_complaints, name="mine"),
    path("new/<int:booking_pk>/", views.create, name="create"),
    path("<int:pk>/", views.detail, name="detail"),
]
