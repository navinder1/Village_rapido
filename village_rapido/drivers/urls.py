from django.urls import path

from . import views

app_name = "drivers"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("profile/", views.profile, name="profile"),
    path("profile/edit/", views.edit_profile, name="edit_profile"),
    path("vehicle/", views.vehicle_details, name="vehicle_details"),
    path("documents/", views.documents, name="documents"),
    path("availability/toggle/", views.toggle_availability, name="toggle_availability"),
    path("location/update/", views.update_location, name="update_location"),
    path("files/<int:pk>/<str:kind>/", views.document_file, name="document_file"),
]
