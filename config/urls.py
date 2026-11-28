from django.urls import include, path

urlpatterns = [
    path("health/", include("warehouse.health_urls")),
    path("api/", include("warehouse.urls")),
]
