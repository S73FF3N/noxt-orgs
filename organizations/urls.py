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
    path("", views.home, name="home"),
    path("wettbewerb/<int:pk>/teilnahme/", views.competition_membership, name="competition-membership"),
    path("wettbewerb/<int:pk>/leitung/", views.lead, name="lead"),
    path("anfrage/<int:pk>/", views.decide_request, name="decide-request"),
    path("verwaltung/link/", views.link_create, name="link-create"),
    path("verwaltung/link/<int:pk>/widerrufen/", views.link_revoke, name="link-revoke"),
    path("beitreten/<str:token>/", views.join_link, name="join-link"),
    path("verwaltung/darstellung/", views.branding, name="branding"),
    path("verwaltung/protokoll/", views.audit, name="audit"),
]
