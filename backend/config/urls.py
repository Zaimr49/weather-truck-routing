from django.urls import path

from routing.views import GeocodeView, PlanView

urlpatterns = [
    path("api/geocode", GeocodeView.as_view()),
    path("api/plan", PlanView.as_view()),
]
