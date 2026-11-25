import uuid

from django.conf import settings
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from dotenv import dotenv_values
from google import genai

from .models import SavedRecipe

DRAFT_KEY = "smartchef_draft"

LANGUAGES = ("kk", "ru")
MINUTES = ("15", "30", "60")

TEXT = {
    "kk": {
        "empty": "Өнімдерді енгізіңіз (3–500 таңба).",
        "minutes": "Пісіру уақытын 15, 30 немесе 60 минуттан таңдаңыз.",
        "no_key": ".env файлына GEMINI_API_KEY кілтін енгізіңіз.",
        "api": "Рецепт алу мүмкін болмады. Кейінірек қайталап көріңіз.",
        "lang_name": "қазақ",
        "veg": "Рецепт етсіз болуы керек.",
    },
    "ru": {
        "empty": "Введите продукты (3–500 символов).",
        "minutes": "Выберите время готовки: 15, 30 или 60 минут.",
        "no_key": "Добавьте ключ GEMINI_API_KEY в файл .env.",
        "api": "Не удалось получить рецепт. Попробуйте позже.",
        "lang_name": "русском",
        "veg": "Рецепт должен быть без мяса.",
    },
}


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


def index(request):
    context = {
        "language": "kk",
        "products": "",
        "minutes": "30",
        "vegetarian": False,
        "recipe": "",
        "error": "",
        "can_save": False,
    }

    if request.method == "GET":
        language = request.GET.get("language", "kk")
        context["language"] = language if language in LANGUAGES else "kk"
        return render(request, "recipes/index.html", context)

    language = request.POST.get("language", "kk")
    language = language if language in LANGUAGES else "kk"
    products = request.POST.get("products", "")
    minutes = request.POST.get("minutes", "30")
    vegetarian = request.POST.get("vegetarian") == "1"
    action = request.POST.get("action", "")
    text = TEXT[language]

    context.update(
        language=language,
        products=products,
        minutes=minutes if minutes in MINUTES else "30",
        vegetarian=vegetarian,
    )

    if action == "language":
        request.session.pop(DRAFT_KEY, None)
    if action != "generate":
        return render(request, "recipes/index.html", context)

    request.session.pop(DRAFT_KEY, None)

    clean_products = products.strip()
    if not 3 <= len(clean_products) <= 500:
        context["error"] = text["empty"]
        return render(request, "recipes/index.html", context)
    if minutes not in MINUTES:
        context["error"] = text["minutes"]
        return render(request, "recipes/index.html", context)

    config = dotenv_values(settings.BASE_DIR / ".env")
    api_key = (config.get("GEMINI_API_KEY") or "").strip()
    model = (config.get("GEMINI_MODEL") or "").strip() or "gemini-3.8-flash"

    if not api_key or api_key == "PASTE_YOUR_KEY_HERE":
        context["error"] = text["no_key"]
        return render(request, "recipes/index.html", context)

    prompt = build_prompt(clean_products, minutes, vegetarian, language)
    try:
        client = genai.Client(api_key=api_key)
        interaction = client.interactions.create(model=model, input=prompt)
        recipe = (interaction.output_text or "").strip()
    except Exception:
        recipe = ""

    if recipe:
        context["recipe"] = recipe
        context["can_save"] = True
        request.session[DRAFT_KEY] = {
            "token": str(uuid.uuid4()),
            "products": clean_products,
            "recipe": recipe,
            "language": language,
            "minutes": int(minutes),
            "vegetarian": bool(vegetarian),
        }
    else:
        context["error"] = text["api"]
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
    language = draft["language"] if draft["language"] in LANGUAGES else "kk"
    return redirect(f"{reverse('recipes:saved_recipes')}?language={language}")


def saved_recipes(request):
    language = request.GET.get("language", "kk")
    language = language if language in LANGUAGES else "kk"
    return render(
        request,
        "recipes/saved.html",
        {"saved_recipes": SavedRecipe.objects.all(), "language": language},
    )
