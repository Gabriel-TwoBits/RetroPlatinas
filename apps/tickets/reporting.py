from apps.games.models import PlayerGame
from apps.games.sets import session_game


def can_report(user, achievement):
    """Only a player with a recorded session of the game reports its achievements."""
    return (
        user.is_authenticated
        and PlayerGame.objects.filter(user=user, game=session_game(achievement.game)).exists()
    )
