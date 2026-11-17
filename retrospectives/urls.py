from django.urls import path

from .views.entry_views import (
    entry_reaction,
    delete_retrospective_entry,
    reorder_retrospective_entries,
    retrospective_entries,
    review_entry,
)
from .views.list_views import create_retrospective_list, delete_retrospective_list
from .views.retrospective_views import retrospective_detail, retrospectives

app_name = "retrospectives"

urlpatterns = [
    path("boards/<int:board_id>/", retrospectives, name="board-retrospectives"),
    path("<int:retrospective_id>/", retrospective_detail, name="retrospective-detail"),
    path("<int:retrospective_id>/lists/", create_retrospective_list, name="retrospective-lists"),
    path("<int:retrospective_id>/lists/<int:list_id>/", delete_retrospective_list, name="retrospective-list-detail"),
    path("lists/<int:list_id>/entries/", retrospective_entries, name="retrospective-entries"),
    path("lists/<int:list_id>/entries/reorder/", reorder_retrospective_entries, name="retrospective-entries-reorder"),
    path("entries/<int:entry_id>/review/", review_entry, name="retrospective-entry-review"),
    path("entries/<int:entry_id>/", delete_retrospective_entry, name="retrospective-entry-delete"),
    path("entries/<int:entry_id>/reaction/", entry_reaction, name="retrospective-entry-reaction"),
]
