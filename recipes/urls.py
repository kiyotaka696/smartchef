from django.urls import path
from . import editor, views

app_name = "recipes"
urlpatterns = [
    path("", views.index, name="index"),
    path("save/", views.save_recipe, name="save_recipe"),
    path("saved/", views.saved_recipes, name="saved_recipes"),
    path("cook/", views.cook_draft, name="cook_draft"),
    path("cook/<int:pk>/", views.cook_saved, name="cook_saved"),
    path("saved/<int:pk>/edit/", editor.edit_recipe, name="edit_recipe"),
    path("saved/<int:pk>/propose/", editor.propose_edit, name="propose_edit"),
    path("saved/<int:pk>/accept/", editor.accept_edit, name="accept_edit"),
    path("saved/<int:pk>/reject/", editor.reject_edit, name="reject_edit"),
    path("saved/<int:pk>/undo/", editor.undo_edit, name="undo_edit"),
]
