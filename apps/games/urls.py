from django.urls import path

from apps.games import views

urlpatterns = [
    path("games/", views.games_list, name="games_list"),
    path("games/results/", views.games_results, name="games_results"),
    path("games/<int:game_id>/", views.game_detail, name="game_detail"),
    path(
        "games/<int:game_id>/panel/achievements/",
        views.game_achievements_panel,
        name="game_achievements_panel",
    ),
    path("games/<int:game_id>/play/", views.subset_opt_in, name="subset_opt_in"),
    path("games/<int:game_id>/subsets/new/", views.new_subset, name="subset_new"),
]
