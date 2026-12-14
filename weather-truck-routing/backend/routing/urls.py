from django.urls import path

from . import views

urlpatterns = [
    path("plan/", views.plan),
    path("heatmap/", views.heatmap),
    path("health/", views.health),
    path("diag/", views.diag),
]