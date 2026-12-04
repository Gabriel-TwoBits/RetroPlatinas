from django.contrib.auth import views as auth_views
from django.urls import path

from apps.accounts import views
from apps.accounts.forms import LimitedPasswordResetForm, LoginForm

urlpatterns = [
    path("i18n/setlang/", views.set_language, name="set_language"),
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
        views.PasswordChangeView.as_view(template_name="accounts/password-change-form.html"),
        name="password_change",
    ),
    path(
        "password_change/done/",
        auth_views.PasswordChangeDoneView.as_view(
            template_name="accounts/password-change-done.html"
        ),
        name="password_change_done",
    ),
    path(
        "password_reset/",
        auth_views.PasswordResetView.as_view(
            template_name="accounts/password-reset-form.html",
            email_template_name="accounts/password-reset-email.txt",
            subject_template_name="accounts/password-reset-subject.txt",
            form_class=LimitedPasswordResetForm,
        ),
        name="password_reset",
    ),
    path(
        "password_reset/done/",
        auth_views.PasswordResetDoneView.as_view(template_name="accounts/password-reset-done.html"),
        name="password_reset_done",
    ),
    path(
        "reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="accounts/password-reset-confirm.html"
        ),
        name="password_reset_confirm",
    ),
    path(
        "reset/done/",
        auth_views.PasswordResetCompleteView.as_view(
            template_name="accounts/password-reset-complete.html"
        ),
        name="password_reset_complete",
    ),
    path("verify-email/sent/", views.verify_email_sent, name="verify_email_sent"),
    path("verify-email/resend/", views.resend_verification, name="verify_email_resend"),
    path("verify-email/<uidb64>/<token>/", views.verify_email, name="verify_email"),
    path("ranking/", views.ranking, name="ranking"),
    path("users/<str:username>/", views.user_detail, name="user_detail"),
    path("users/<str:username>/edit/", views.edit_profile, name="edit_profile"),
    path("users/<str:username>/delete/", views.delete_account, name="delete_account"),
    path("users/<str:username>/reset-progress/", views.reset_progress, name="reset_progress"),
    path(
        "users/<str:username>/reset-progress/confirm/",
        views.reset_progress_confirm,
        name="reset_progress_confirm",
    ),
    path("users/<str:username>/friends/", views.user_friends, name="user_friends"),
    path("users/<str:username>/follow/", views.follow, name="user_follow"),
    path("users/<str:username>/unfollow/", views.unfollow, name="user_unfollow"),
    path("users/<str:username>/panel/<slug:tab>/", views.user_panel, name="user_panel"),
]
