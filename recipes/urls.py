from django.urls import path
from . import views

app_name = "recipes"
urlpatterns = [
    path("", views.index, name="index"),
    path("save/", views.save_recipe, name="save_recipe"),
    path("saved/", views.saved_recipes, name="saved_recipes"),
    path("cook/", views.cook_draft, name="cook_draft"),
    path("cook/<int:pk>/", views.cook_saved, name="cook_saved"),
]
