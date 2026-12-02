from django.contrib.auth import views as auth_views
from django.urls import path

from apps.accounts import views
from apps.accounts.forms import LoginForm

urlpatterns = [
    path("register/", views.register, name="register"),
    path(
        "login/",
        auth_views.LoginView.as_view(
            template_name="accounts/login.html", authentication_form=LoginForm
        ),
        name="login",
    ),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path(
        "password_change/",
        auth_views.PasswordChangeView.as_view(template_name="accounts/password-change-form.html"),
        name="password_change",
    ),
    path(
        "password_change/done/",
        auth_views.PasswordChangeDoneView.as_view(
            template_name="accounts/password-change-done.html"
        ),
        name="password_change_done",
    ),
    path("ranking/", views.ranking, name="ranking"),
    path("users/<str:username>/", views.user_detail, name="user_detail"),
    path("users/<str:username>/edit/", views.edit_profile, name="edit_profile"),
    path("users/<str:username>/friends/", views.user_friends, name="user_friends"),
    path("users/<str:username>/follow/", views.follow, name="user_follow"),
    path("users/<str:username>/unfollow/", views.unfollow, name="user_unfollow"),
    path("users/<str:username>/panel/<slug:tab>/", views.user_panel, name="user_panel"),
]
