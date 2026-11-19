from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("history/", views.history, name="history"),
    path("history/export.csv", views.export_csv, name="export_csv"),
    path("api/simulate/", views.simulate_api, name="simulate_api"),
]
