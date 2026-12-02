from django.urls import path

from apps.set_requests import views

urlpatterns = [
    path("games/requested/", views.most_requested_games, name="most_requested_games"),
    path("games/<int:game_id>/request-set/", views.request_game_set, name="set_request"),
    path(
        "games/<int:game_id>/withdraw-set-request/",
        views.withdraw_set_request,
        name="set_request_withdraw",
    ),
]
