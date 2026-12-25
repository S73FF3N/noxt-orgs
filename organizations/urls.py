from django.urls import path

from . import views

app_name = "organizations"

urlpatterns = [
    path("wechseln/", views.switch, name="switch"),
    path("wettbewerb/wechseln/", views.switch_competition_view, name="switch-competition"),
    path("verwaltung/", views.manage, name="manage"),
    path("verwaltung/wettbewerb/neu/", views.competition_edit, name="competition-new"),
    path("verwaltung/wettbewerb/<int:pk>/", views.competition_edit, name="competition-edit"),
    path("verwaltung/einladen/", views.invite, name="invite"),
    path("verwaltung/einladung/<int:pk>/", views.invitation_action, name="invitation-action"),
    path("verwaltung/mitglied/<int:user_id>/entfernen/", views.member_remove, name="member-remove"),
    path("einladung/<str:token>/", views.invitation, name="invitation"),
]
