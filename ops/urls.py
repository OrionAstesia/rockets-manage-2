from django.urls import path

from .views import (
    SaveHomeView,
    SavePayloadsView,
    SaveRocketsView,
    SaveSitesView,
    ScheduleView,
    ksp_confirm,
    ksp_preview,
)

app_name = "ops"

urlpatterns = [
    path("saves/<int:pk>/", SaveHomeView.as_view(), name="save_home"),
    path("saves/<str:name>/", SaveHomeView.as_view(), name="save_by_name"),
    path("saves/<int:pk>/ksp/preview/", ksp_preview, name="ksp_preview"),
    path("saves/<int:pk>/ksp/confirm/", ksp_confirm, name="ksp_confirm"),
    path("saves/<int:pk>/rockets/", SaveRocketsView.as_view(), name="save_rockets"),
    path("saves/<int:pk>/payloads/", SavePayloadsView.as_view(), name="save_payloads"),
    path("saves/<int:pk>/sites/", SaveSitesView.as_view(), name="save_sites"),
    path("schedule/", ScheduleView.as_view(), name="schedule"),
]
