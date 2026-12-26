from django.urls import path

from questlines import views

urlpatterns = [
    path("create", views.CreateQuestlineView.as_view(), name="questline-create"),
    path("<int:pk>/edit", views.EditQuestlineView.as_view(), name="questline-edit"),
    path(
        "<int:pk>/update-questline-status",
        views.UpdateQuestlineStatusView.as_view(),
        name="questline-status",
    ),
    path(
        "<int:pk>/delete-questline",
        views.DeleteQuestlineView.as_view(),
        name="questline-delete",
    ),
    path(
        "<int:pk>/get-questline-updated-at",
        views.GetQuestlineUpdatedAtView.as_view(),
        name="get-questline-updated-at",
    ),
    path(
        "<int:pk>/accept/", views.AcceptQuestlineView.as_view(), name="questline-accept"
    ),
    path(
        "<int:pk>/duplicate/",
        views.DuplicateQuestlineView.as_view(),
        name="questline-duplicate",
    ),
    path(
        "<int:pk>/map-public",
        views.PublicQuestlineDetailView.as_view(),
        name="map-public",
    ),
    path("<int:pk>/map-edit", views.EditMapView.as_view(), name="map-edit"),
    path(
        "<int:pk>/map/add-quest", views.CreateQuestView.as_view(), name="quest-create"
    ),
    path("quest/<int:pk>/edit", views.EditQuestView.as_view(), name="quest-edit"),
    path("quest/<int:pk>/move", views.MoveQuestView.as_view(), name="quest-move"),
    path("quest/<int:pk>/delete", views.DeleteQuestView.as_view(), name="quest-delete"),
]
