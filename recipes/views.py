import uuid

from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from dotenv import dotenv_values
from google import genai

from .catalog import CATEGORIES, PRODUCTS, build_products
from .models import SavedRecipe

DRAFT_KEY = "smartchef_draft"
LANGUAGES = ("kk", "ru")
MINUTES = ("15", "30", "60")
PRODUCT_IDS = {product["id"] for product in PRODUCTS}

TEXT = {
    "kk": {
        "minutes": "Пісіру уақытын 15, 30 немесе 60 минуттан таңдаңыз.",
        "no_key": ".env файлына GEMINI_API_KEY кілтін енгізіңіз.",
        "api": "Рецепт алу мүмкін болмады. Кейінірек қайталап көріңіз.",
    },
    "ru": {
        "minutes": "Выберите время готовки: 15, 30 или 60 минут.",
        "no_key": "Добавьте ключ GEMINI_API_KEY в файл .env.",
        "api": "Не удалось получить рецепт. Попробуйте позже.",
    },
}


def clean_language(value):
    return value if value in LANGUAGES else "kk"


def valid_selected_ids(raw_ids):
    """Keep only known catalog IDs, without duplicates, in the original order."""
    return [product_id for product_id in dict.fromkeys(raw_ids) if product_id in PRODUCT_IDS]


def build_prompt(products, minutes, vegetarian, language):
    if language == "ru":
        lines = [
            f"Продукты: {products}.",
            f"Время приготовления: не больше {minutes} минут.",
            "Рецепт должен быть без мяса." if vegetarian else "",
            "Ответь на русском языке. Дай ровно один рецепт в виде простого текста:",
            "название, время, ингредиенты, пронумерованные шаги и совет.",
        ]
    else:
        lines = [
            f"Өнімдер: {products}.",
            f"Пісіру уақыты: {minutes} минуттан аспасын.",
            "Рецепт етсіз болуы керек." if vegetarian else "",
            "Қазақ тілінде жауап бер. Дәл бір рецептті қарапайым мәтінмен бер:",
            "атауы, уақыты, ингредиенттері, нөмірленген қадамдары және кеңесі.",
        ]
    return "\n".join(line for line in lines if line)


def base_context(language):
    return {
        "language": language,
        "products": "",
        "minutes": "30",
        "vegetarian": False,
        "recipe": "",
        "error": "",
        "can_save": False,
        "categories": CATEGORIES,
        "catalog_products": PRODUCTS,
        "selected_products": [],
        "catalog_data": {"categories": CATEGORIES, "products": PRODUCTS, "language": language},
    }


def index(request):
    if request.method == "GET":
        context = base_context(clean_language(request.GET.get("language", "kk")))
        return render(request, "recipes/index.html", context)

    language = clean_language(request.POST.get("language", "kk"))
    products = request.POST.get("products", "")
    minutes = request.POST.get("minutes", "30")
    vegetarian = request.POST.get("vegetarian") == "1"
    action = request.POST.get("action", "")
    raw_ids = request.POST.getlist("selected_products")
    text = TEXT[language]

    context = base_context(language)
    context.update(
        products=products,
        minutes=minutes if minutes in MINUTES else "30",
        vegetarian=vegetarian,
        selected_products=valid_selected_ids(raw_ids),
    )

    if action == "language":
        request.session.pop(DRAFT_KEY, None)
    if action != "generate":
        return render(request, "recipes/index.html", context)

    request.session.pop(DRAFT_KEY, None)

    try:
        selected, combined = build_products(raw_ids, products, language)
    except ValueError as exc:
        context["error"] = str(exc)
        return render(request, "recipes/index.html", context)
    context["selected_products"] = selected

    if minutes not in MINUTES:
        context["error"] = text["minutes"]
        return render(request, "recipes/index.html", context)

    config = dotenv_values(settings.BASE_DIR / ".env")
    api_key = (config.get("GEMINI_API_KEY") or "").strip()
    model = (config.get("GEMINI_MODEL") or "").strip() or "gemini-3.8-flash"

    if not api_key or api_key == "PASTE_YOUR_KEY_HERE":
        context["error"] = text["no_key"]
        return render(request, "recipes/index.html", context)

    prompt = build_prompt(combined, minutes, vegetarian, language)
    try:
        client = genai.Client(api_key=api_key)
        interaction = client.interactions.create(model=model, input=prompt)
        recipe = (interaction.output_text or "").strip()
    except Exception:
        recipe = ""

    if not recipe:
        context["error"] = text["api"]
        return render(request, "recipes/index.html", context)

    context["recipe"] = recipe
    context["can_save"] = True
    request.session[DRAFT_KEY] = {
        "token": str(uuid.uuid4()),
        "products": combined,
        "recipe": recipe,
        "language": language,
        "minutes": int(minutes),
        "vegetarian": bool(vegetarian),
    }
    return render(request, "recipes/index.html", context)


@require_POST
def save_recipe(request):
    draft = request.session.get(DRAFT_KEY)
    if not draft:
        return redirect("recipes:index")

    SavedRecipe.objects.get_or_create(
        token=draft["token"],
        defaults={
            "products": draft["products"],
            "recipe": draft["recipe"],
            "language": draft["language"],
            "minutes": draft["minutes"],
            "vegetarian": draft["vegetarian"],
        },
    )
    language = clean_language(draft["language"])
    return redirect(f"{reverse('recipes:saved_recipes')}?language={language}")


def saved_recipes(request):
    language = clean_language(request.GET.get("language", "kk"))
    return render(
        request,
        "recipes/saved.html",
        {"saved_recipes": SavedRecipe.objects.all(), "language": language},
    )
