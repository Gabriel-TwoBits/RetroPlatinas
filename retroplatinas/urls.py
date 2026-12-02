from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("i18n/", include("django.conf.urls.i18n")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.core.urls")),
    path("", include("apps.games.urls")),
    path("", include("apps.achievements.urls")),
    path("", include("apps.comments.urls")),
    path("", include("apps.tickets.urls")),
    path("", include("apps.set_requests.urls")),
    path("", include("apps.developers.urls")),
    path("", include("apps.claims.urls")),
    path("", include("apps.notifications.urls")),
    path("", include("apps.leaderboards.urls")),
    path("", include("apps.api.urls")),
    path("", include("apps.images.urls")),
    # Uploads under MEDIA_URL, served in DEBUG only; clients fetch images through apps.images.
    *static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT),
]
