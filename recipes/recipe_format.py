"""Strict structured recipe format for SmartChef cooking mode (lab 6).

A new recipe is stored in the existing SavedRecipe.recipe TextField as:

    SMARTCHEF_JSON_V1\n{"title": ..., "ingredients": [...], "steps": [...]}

Older recipes are plain text: they are shown as-is and never split into steps.
"""

import json

PREFIX = "SMARTCHEF_JSON_V1\n"
MAX_RESPONSE = 30000
TITLE_MAX = 120
INGREDIENTS_MAX = 24
INGREDIENT_LEN = 200
STEPS_MAX = 12
STEP_LEN = 1200
KEYS = {"title", "ingredients", "steps"}


class RecipeFormatError(ValueError):
    """The model answer is not a valid structured recipe."""


def _reject_duplicates(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise RecipeFormatError(f"duplicate key: {key}")
        data[key] = value
    return data


def _strip_code_fence(text):
    """Allow the common ```json ... ``` wrapper, nothing else."""
    text = text.strip()
    if text.startswith("```"):
        first_newline = text.find("\n")
        if first_newline == -1 or not text.endswith("```"):
            raise RecipeFormatError("broken code fence")
        text = text[first_newline + 1:-3].strip()
    return text


def _clean_lines(value, name, max_items, max_len):
    if not isinstance(value, list):
        raise RecipeFormatError(f"{name} must be a list")
    if not 1 <= len(value) <= max_items:
        raise RecipeFormatError(f"{name}: 1–{max_items} items")
    cleaned = []
    for item in value:
        if not isinstance(item, str):
            raise RecipeFormatError(f"{name}: items must be strings")
        item = item.strip()
        if not item or len(item) > max_len:
            raise RecipeFormatError(f"{name}: empty or too long item")
        cleaned.append(item)
    return cleaned


def validate(data):
    """Check a decoded object and return a clean copy."""
    if not isinstance(data, dict):
        raise RecipeFormatError("answer must be a JSON object")
    if set(data) != KEYS:
        raise RecipeFormatError("keys must be exactly title, ingredients, steps")
    title = data["title"]
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= TITLE_MAX:
        raise RecipeFormatError("title: 1–120 characters")
    return {
        "title": title.strip(),
        "ingredients": _clean_lines(data["ingredients"], "ingredients", INGREDIENTS_MAX, INGREDIENT_LEN),
        "steps": _clean_lines(data["steps"], "steps", STEPS_MAX, STEP_LEN),
    }


def parse_model_answer(text):
    """Parse the raw Gemini answer. Raises RecipeFormatError on any problem."""
    if not isinstance(text, str) or not text.strip():
        raise RecipeFormatError("empty answer")
    if len(text) > MAX_RESPONSE:
        raise RecipeFormatError("answer is too long")
    body = _strip_code_fence(text)
    try:
        data = json.loads(body, object_pairs_hook=_reject_duplicates)
    except RecipeFormatError:
        raise
    except (ValueError, TypeError) as exc:
        raise RecipeFormatError("invalid JSON") from exc
    return validate(data)


def encode(recipe):
    """Serialize a validated recipe for the recipe TextField."""
    return PREFIX + json.dumps(validate(recipe), ensure_ascii=False)


def decode(stored):
    """Return the structured recipe, or None for legacy/broken text."""
    if not isinstance(stored, str) or not stored.startswith(PREFIX):
        return None
    try:
        return validate(json.loads(stored[len(PREFIX):], object_pairs_hook=_reject_duplicates))
    except (ValueError, TypeError):
        return None


def as_text(stored, language="kk"):
    """Readable plain text for any stored recipe (structured or legacy)."""
    recipe = decode(stored)
    if recipe is None:
        return stored
    ingredients_label = "Ингредиенты" if language == "ru" else "Ингредиенттер"
    steps_label = "Шаги" if language == "ru" else "Қадамдар"
    lines = [recipe["title"], "", ingredients_label + ":"]
    lines += [f"• {item}" for item in recipe["ingredients"]]
    lines += ["", steps_label + ":"]
    lines += [f"{number}. {step}" for number, step in enumerate(recipe["steps"], start=1)]
    return "\n".join(lines)
