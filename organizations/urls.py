from django.urls import path

from . import views

app_name = "organizations"

urlpatterns = [
    path("wechseln/", views.switch, name="switch"),
]
