from django.urls import path

from apps.tickets import views

urlpatterns = [
    path(
        "games/<int:game_id>/achievements/<int:achievement_id>/tickets/new/",
        views.new_ticket,
        name="ticket_new",
    ),
    path("tickets/<int:ticket_id>/", views.ticket_detail, name="ticket_detail"),
    path("tickets/<int:ticket_id>/state/", views.set_ticket_state, name="ticket_state"),
]
