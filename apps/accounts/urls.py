from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("home/", views.home, name="home"),
    path("profile/", views.profile, name="profile"),
    path("password/", views.PasswordChangeView.as_view(), name="password_change"),
    path("roles/add/<str:role>/", views.add_role, name="add_role"),
    path("roles/switch/<str:role>/", views.switch_view, name="switch_view"),
    path("notifications/", views.notifications, name="notifications"),
    path("notifications/read-all/", views.notifications_mark_all, name="notifications_mark_all"),
    path("notifications/<int:pk>/", views.notification_open, name="notification_open"),
]
