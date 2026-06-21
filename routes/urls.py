from django.urls import path
from .views import FuelPlanAPIView

urlpatterns = [
    path('route/fuel-plan/', FuelPlanAPIView.as_view(), name='fuel-plan'),
]
