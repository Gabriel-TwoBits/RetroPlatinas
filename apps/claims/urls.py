from django.urls import path

from apps.claims import views

urlpatterns = [
    path("games/<int:game_id>/claim/", views.claim_game, name="claim_game"),
    path("claims/<int:claim_id>/renew/", views.renew_claim, name="claim_renew"),
    path("claims/<int:claim_id>/release/", views.release_claim, name="claim_release"),
    path("claims/<int:claim_id>/collaborate/", views.ask_to_collaborate, name="claim_collaborate"),
    path(
        "collaborations/<int:collaboration_id>/accept/",
        views.accept_collaboration,
        name="collaboration_accept",
    ),
    path(
        "collaborations/<int:collaboration_id>/reject/",
        views.reject_collaboration,
        name="collaboration_reject",
    ),
]
