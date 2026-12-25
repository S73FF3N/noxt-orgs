from django.urls import path

from . import views

app_name = "organizations"

urlpatterns = [
    path("wechseln/", views.switch, name="switch"),
    path("wettbewerb/wechseln/", views.switch_competition_view, name="switch-competition"),
    path("verwaltung/", views.manage, name="manage"),
    path("verwaltung/wettbewerb/neu/", views.competition_edit, name="competition-new"),
    path("verwaltung/wettbewerb/<int:pk>/", views.competition_edit, name="competition-edit"),
]
