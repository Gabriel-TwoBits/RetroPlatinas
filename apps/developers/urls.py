from django.urls import path

from apps.developers import views

urlpatterns = [
    path("developers/apply/", views.developer_apply, name="developer_apply"),
]
