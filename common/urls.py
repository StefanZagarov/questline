from django.urls import path

from common import views

# from common import views

urlpatterns = [
    path("", views.HomePageView.as_view(), name="home"),
    path("explore", views.ExploreQuestlinesView.as_view(), name="explore"),
    path(
        "get-latest-questline-updated-at",
        views.GetLatestQuestlineUpdatedAtView.as_view(),
        name="get-latest-questline-updated-at",
    ),
]
