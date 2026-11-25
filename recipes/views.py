import json
import uuid

from django.conf import settings
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST
from dotenv import dotenv_values
from google import genai

from . import recipe_format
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
        "format": "Жауап дайындау режимінің форматына сәйкес емес. Рецепт сақталмады, қайталап көріңіз.",
    },
    "ru": {
        "minutes": "Выберите время готовки: 15, 30 или 60 минут.",
        "no_key": "Добавьте ключ GEMINI_API_KEY в файл .env.",
        "api": "Не удалось получить рецепт. Попробуйте позже.",
        "format": "Ответ не подходит для режима готовки. Рецепт не сохранён, попробуйте ещё раз.",
    },
}


def clean_language(value):
    return value if value in LANGUAGES else "kk"


def valid_selected_ids(raw_ids):
    """Keep only known catalog IDs, without duplicates, in the original order."""
    return [product_id for product_id in dict.fromkeys(raw_ids) if product_id in PRODUCT_IDS]


JSON_RULES = (
    'Return ONLY one JSON object, no markdown, no extra text: '
    '{"title": string (1-120 chars), "ingredients": [1-24 non-empty strings, each <= 200 chars], '
    '"steps": [1-12 non-empty strings, each <= 1200 chars, one action per step, in order]}. '
    "No other keys."
)


def build_prompt(products, minutes, vegetarian, language):
    if language == "ru":
        lines = [
            f"Продукты: {products}.",
            f"Время приготовления: не больше {minutes} минут.",
            "Рецепт должен быть без мяса." if vegetarian else "",
            "Дай ровно один рецепт. Все тексты внутри JSON — на русском языке.",
            JSON_RULES,
        ]
    else:
        lines = [
            f"Өнімдер: {products}.",
            f"Пісіру уақыты: {minutes} минуттан аспасын.",
            "Рецепт етсіз болуы керек." if vegetarian else "",
            "Дәл бір рецепт бер. JSON ішіндегі барлық мәтін қазақ тілінде болсын.",
            JSON_RULES,
        ]
    return "\n".join(line for line in lines if line)


def demo_answer(language):
    """Fixed local recipe for SMARTCHEF_DEMO=1 (no API key, not a Gemini answer)."""
    if language == "ru":
        recipe = {
            "title": "Омлет с сыром (демо)",
            "ingredients": ["Яйца — 3 шт.", "Сыр — 50 г", "Молоко — 50 мл", "Соль — щепотка"],
            "steps": [
                "Взбей яйца с молоком и солью.",
                "Натри сыр на тёрке.",
                "Вылей смесь на разогретую сковороду и готовь 4 минуты.",
                "Посыпь сыром, накрой крышкой и подожди 1 минуту.",
            ],
        }
    else:
        recipe = {
            "title": "Ірімшік қосылған омлет (демо)",
            "ingredients": ["Жұмыртқа — 3 дана", "Ірімшік — 50 г", "Сүт — 50 мл", "Тұз — бір шымшым"],
            "steps": [
                "Жұмыртқаны сүт пен тұзбен бірге шайқа.",
                "Ірімшікті үккіштен өткіз.",
                "Қоспаны қызған табаға құйып, 4 минут пісір.",
                "Үстіне ірімшік себіп, қақпағын жауып, 1 минут күт.",
            ],
        }
    return json.dumps(recipe, ensure_ascii=False)


def base_context(language):
    return {
        "language": language,
        "products": "",
        "minutes": "30",
        "vegetarian": False,
        "recipe": "",
        "error": "",
        "can_save": False,
        "recipe_data": None,
        "is_demo": False,
        "has_draft": False,
        "categories": CATEGORIES,
        "catalog_products": PRODUCTS,
        "selected_products": [],
        "catalog_data": {"categories": CATEGORIES, "products": PRODUCTS, "language": language},
    }


def index(request):
    if request.method == "GET":
        context = base_context(clean_language(request.GET.get("language", "kk")))
        draft = request.session.get(DRAFT_KEY)
        if request.GET.get("draft") == "1" and draft:
            # Back from cooking mode: show the unsaved draft again, no API call.
            context.update(show_recipe(draft.get("recipe", ""), context["language"]))
            context.update(can_save=True, has_draft=True)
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
    demo = (config.get("SMARTCHEF_DEMO") or "").strip() == "1"
    api_key = (config.get("GEMINI_API_KEY") or "").strip()
    model = (config.get("GEMINI_MODEL") or "").strip() or "gemini-3.8-flash"

    if demo:
        answer = demo_answer(language)
    else:
        if not api_key or api_key == "PASTE_YOUR_KEY_HERE":
            context["error"] = text["no_key"]
            return render(request, "recipes/index.html", context)

        prompt = build_prompt(combined, minutes, vegetarian, language)
        try:
            client = genai.Client(api_key=api_key)
            interaction = client.interactions.create(model=model, input=prompt)
            answer = (interaction.output_text or "").strip()
        except Exception:
            answer = ""

        if not answer:
            context["error"] = text["api"]
            return render(request, "recipes/index.html", context)

    try:
        structured = recipe_format.parse_model_answer(answer)
    except recipe_format.RecipeFormatError:
        context["error"] = text["format"]
        return render(request, "recipes/index.html", context)

    stored = recipe_format.encode(structured)
    request.session[DRAFT_KEY] = {
        "token": str(uuid.uuid4()),
        "products": combined,
        "recipe": stored,
        "language": language,
        "minutes": int(minutes),
        "vegetarian": bool(vegetarian),
    }
    context.update(show_recipe(stored, language), can_save=True, is_demo=demo, has_draft=True)
    return render(request, "recipes/index.html", context)


def show_recipe(stored, language):
    """Template values for one stored recipe (structured or legacy text)."""
    return {
        "recipe": recipe_format.as_text(stored, language),
        "recipe_data": recipe_format.decode(stored),
    }


@require_GET
def cook_draft(request):
    draft = request.session.get(DRAFT_KEY)
    if not draft:
        return redirect("recipes:index")
    language = clean_language(request.GET.get("language") or draft.get("language", "kk"))
    exit_url = f"{reverse('recipes:index')}?draft=1&language={language}"
    return cooking_page(request, draft.get("recipe", ""), language, exit_url, "draft")


@require_GET
def cook_saved(request, pk):
    item = get_object_or_404(SavedRecipe, pk=pk)
    language = clean_language(request.GET.get("language") or item.language)
    exit_url = f"{reverse('recipes:saved_recipes')}?language={language}#recipe-{item.pk}"
    return cooking_page(request, item.recipe, language, exit_url, f"saved-{item.pk}")


def cooking_page(request, stored, language, exit_url, recipe_key):
    recipe = recipe_format.decode(stored)
    context = {"language": language, "exit_url": exit_url}
    if recipe is None:
        return render(request, "recipes/cooking_unavailable.html", context, status=422)
    context.update(
        recipe=recipe,
        cooking_data={"language": language, "recipe_key": recipe_key, "steps": recipe["steps"]},
    )
    return render(request, "recipes/cooking.html", context)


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
    items = [
        {"item": item, "data": recipe_format.decode(item.recipe), "text": recipe_format.as_text(item.recipe, language)}
        for item in SavedRecipe.objects.all()
    ]
    return render(
        request,
        "recipes/saved.html",
        {"saved_recipes": items, "language": language},
    )
