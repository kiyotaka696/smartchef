import json
from unittest import mock

from django.test import TestCase

from . import recipe_format, views
from .models import SavedRecipe

GOOD = {
    "title": "Картоп омлеті",
    "ingredients": ["Картоп — 2", "Жұмыртқа — 3"],
    "steps": ["Картопты турап қуыр.", "Жұмыртқа құй.", "5 минут пісір."],
}
ONE_STEP = {"title": "Шай", "ingredients": ["Шай"], "steps": ["Шайды дайында."]}


def fake_env(path=None):
    return {"GEMINI_API_KEY": "test-key", "GEMINI_MODEL": "gemini-3.8-flash"}


def fake_client(answer=None, error=None):
    client = mock.Mock()
    if error:
        client.interactions.create.side_effect = error
    else:
        client.interactions.create.return_value = mock.Mock(output_text=answer)
    return mock.Mock(return_value=client)


class GenerateMixin:
    def generate(self, answer=None, error=None, language="kk"):
        with mock.patch.object(views, "dotenv_values", fake_env), \
                mock.patch.object(views.genai, "Client", fake_client(answer, error)):
            return self.client.post("/", {
                "action": "generate",
                "language": language,
                "selected_products": ["potato", "egg"],
                "products": "",
                "minutes": "30",
            })


class RecipeFormatTests(TestCase):
    def test_valid_answer_and_code_fence(self):
        text = "```json\n" + json.dumps(GOOD, ensure_ascii=False) + "\n```"
        self.assertEqual(recipe_format.parse_model_answer(text)["title"], "Картоп омлеті")

    def test_rejects_bad_answers(self):
        bad = [
            "",
            "not json",
            json.dumps({**GOOD, "steps": []}),
            json.dumps({**GOOD, "steps": ["  "]}),
            json.dumps({**GOOD, "steps": "one"}),
            json.dumps({**GOOD, "extra": 1}),
            json.dumps({"title": "x", "ingredients": ["a"]}),
            json.dumps({**GOOD, "steps": ["s"] * 13}),
            json.dumps({**GOOD, "title": "x" * 121}),
            '{"title": "a", "title": "b", "ingredients": ["a"], "steps": ["s"]}',
            "x" * 30001,
        ]
        for answer in bad:
            with self.subTest(answer=answer[:40]):
                with self.assertRaises(recipe_format.RecipeFormatError):
                    recipe_format.parse_model_answer(answer)

    def test_legacy_text_is_not_split(self):
        self.assertIsNone(recipe_format.decode("1. Қадам. 2. Қадам."))
        self.assertEqual(recipe_format.as_text("ескі мәтін"), "ескі мәтін")


class CookingModeTests(GenerateMixin, TestCase):
    # T1
    def test_new_recipe_saved_and_reopened(self):
        response = self.generate(json.dumps(GOOD, ensure_ascii=False))
        self.assertContains(response, "Картоп омлеті")
        self.assertContains(response, "/cook/")
        self.client.post("/save/")
        item = SavedRecipe.objects.get()
        self.assertTrue(item.recipe.startswith(recipe_format.PREFIX))
        response = self.client.get(f"/cook/{item.pk}/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "cooking-data")

    # T2
    def test_bad_answers_are_refused(self):
        for answer, error in [
            ("not json", None),
            (json.dumps({**GOOD, "steps": []}), None),
            ("", None),
            (None, RuntimeError("provider down")),
        ]:
            with self.subTest(answer=answer, error=error):
                response = self.generate(answer, error)
                self.assertContains(response, 'class="error"')
                self.assertNotIn(views.DRAFT_KEY, self.client.session)
                self.assertEqual(self.client.post("/save/").status_code, 302)
                self.assertEqual(SavedRecipe.objects.count(), 0)
                self.assertEqual(self.client.get("/cook/").status_code, 302)

    # T3
    def test_legacy_recipe_and_old_draft(self):
        old = SavedRecipe.objects.create(products="картоп", recipe="Ескі рецепт мәтіні")
        response = self.client.get("/saved/")
        self.assertContains(response, "Ескі рецепт мәтіні")
        self.assertEqual(self.client.get(f"/cook/{old.pk}/").status_code, 422)

        session = self.client.session
        session[views.DRAFT_KEY] = {
            "token": "6f1c1f5e-1111-4222-8333-944455556666", "products": "картоп",
            "recipe": "Ескі draft мәтіні", "language": "kk", "minutes": 30, "vegetarian": False,
        }
        session.save()
        self.assertContains(self.client.get("/?draft=1"), "Ескі draft мәтіні")
        self.assertEqual(self.client.get("/cook/").status_code, 422)
        self.client.post("/save/")
        self.assertEqual(SavedRecipe.objects.count(), 2)

    # T4 / T5 (server side: steps are passed exactly, no empty extra step)
    def test_steps_passed_exactly(self):
        self.generate(json.dumps(ONE_STEP, ensure_ascii=False))
        data = self.client.get("/cook/").context["cooking_data"]
        self.assertEqual(data["steps"], ["Шайды дайында."])
        self.generate(json.dumps(GOOD, ensure_ascii=False))
        data = self.client.get("/cook/").context["cooking_data"]
        self.assertEqual(len(data["steps"]), 3)

    # T6
    def test_exit_keeps_unsaved_draft(self):
        self.generate(json.dumps(GOOD, ensure_ascii=False))
        cooking = self.client.get("/cook/")
        self.assertIn("draft=1", cooking.context["exit_url"])
        response = self.client.get(cooking.context["exit_url"])
        self.assertContains(response, "Картоп омлеті")
        self.assertContains(response, "/save/")
        self.assertEqual(SavedRecipe.objects.count(), 0)

    # T7
    def test_russian_and_script_is_escaped(self):
        evil = {**GOOD, "title": "<script>alert(1)</script>", "steps": ["Шаг <b>1</b>"]}
        response = self.generate(json.dumps(evil), language="ru")
        self.assertContains(response, "Режим готовки")
        self.assertNotContains(response, "<script>alert(1)</script>")
        self.assertContains(response, "&lt;script&gt;")
        cooking = self.client.get("/cook/?language=ru")
        self.assertNotContains(cooking, "<script>alert(1)</script>")

    # T8
    def test_lab5_catalog_and_save_still_work(self):
        response = self.client.get("/")
        self.assertEqual(response.content.decode().count("data-product-id="), 24)
        self.assertEqual(self.client.get("/save/").status_code, 405)
        self.generate(json.dumps(GOOD, ensure_ascii=False))
        self.client.post("/save/")
        self.client.post("/save/")
        self.assertEqual(SavedRecipe.objects.count(), 1)
        self.assertEqual(SavedRecipe.objects.get().products, "Картоп, Жұмыртқа")


from . import editor  # noqa: E402

EDITED = {**GOOD, "title": "Табадағы омлет", "steps": ["Табаны қыздыр.", "Жұмыртқа құй."]}


class RecipeEditorTests(TestCase):
    def setUp(self):
        self.item = SavedRecipe.objects.create(products="картоп", recipe=recipe_format.encode(GOOD))
        self.base = f"/saved/{self.item.pk}"

    def propose(self, answer=None, error=None, text="Пештің орнына табада дайындауға бейімде"):
        with mock.patch.object(editor, "dotenv_values", fake_env), \
                mock.patch.object(editor.genai, "Client", fake_client(answer, error)):
            return self.client.post(self.base + "/propose/", {"request": text, "language": "kk"}, follow=True)

    def pending_token(self):
        return self.client.session[editor.PENDING_KEY]["token"]

    def current(self):
        self.item.refresh_from_db()
        return recipe_format.decode(self.item.recipe)

    def test_empty_request_and_errors_keep_original(self):
        original = self.item.recipe
        self.assertContains(self.propose(json.dumps(EDITED), text="ab"), "3–300")
        self.propose("not json")
        self.propose(json.dumps({**EDITED, "extra": 1}))
        self.propose(None, RuntimeError("timeout"))
        self.assertNotIn(editor.PENDING_KEY, self.client.session)
        self.item.refresh_from_db()
        self.assertEqual(self.item.recipe, original)

    def test_propose_shows_candidate_without_saving(self):
        response = self.propose(json.dumps(EDITED, ensure_ascii=False))
        self.assertContains(response, "Табадағы омлет")
        self.assertEqual(self.current()["title"], GOOD["title"])

    def test_reject_keeps_original(self):
        self.propose(json.dumps(EDITED, ensure_ascii=False))
        self.client.post(self.base + "/reject/", {"token": self.pending_token()})
        self.assertNotIn(editor.PENDING_KEY, self.client.session)
        self.assertEqual(self.current()["title"], GOOD["title"])

    def test_accept_updates_and_double_accept_does_nothing(self):
        self.propose(json.dumps(EDITED, ensure_ascii=False))
        token = self.pending_token()
        self.client.post(self.base + "/accept/", {"token": token})
        self.assertEqual(self.current()["title"], "Табадағы омлет")
        response = self.client.post(self.base + "/accept/", {"token": token}, follow=True)
        self.assertContains(response, "Белсенді ұсыныс жоқ")
        self.assertEqual(self.current()["title"], "Табадағы омлет")
        self.assertEqual(self.client.get(f"/cook/{self.item.pk}/").status_code, 200)

    def test_stale_accept_does_not_overwrite(self):
        self.propose(json.dumps(EDITED, ensure_ascii=False))
        token = self.pending_token()
        SavedRecipe.objects.filter(pk=self.item.pk).update(recipe=recipe_format.encode(ONE_STEP))
        self.client.post(self.base + "/accept/", {"token": token})
        self.assertEqual(self.current()["title"], ONE_STEP["title"])

    def test_wrong_token_is_refused(self):
        self.propose(json.dumps(EDITED, ensure_ascii=False))
        self.client.post(self.base + "/accept/", {"token": "forged"})
        self.assertEqual(self.current()["title"], GOOD["title"])

    def test_undo_exactly_once(self):
        original = self.item.recipe
        self.propose(json.dumps(EDITED, ensure_ascii=False))
        self.client.post(self.base + "/accept/", {"token": self.pending_token()})
        undo_token = self.client.session[editor.UNDO_KEY]["token"]
        self.client.post(self.base + "/undo/", {"token": undo_token})
        self.item.refresh_from_db()
        self.assertEqual(self.item.recipe, original)
        response = self.client.post(self.base + "/undo/", {"token": undo_token}, follow=True)
        self.assertContains(response, "Қайтаратын өзгеріс жоқ")
        self.item.refresh_from_db()
        self.assertEqual(self.item.recipe, original)

    def test_get_is_not_allowed_for_actions_and_legacy_is_refused(self):
        for action in ("propose", "accept", "reject", "undo"):
            self.assertEqual(self.client.get(f"{self.base}/{action}/").status_code, 405)
        legacy = SavedRecipe.objects.create(products="x", recipe="ескі мәтін")
        self.assertEqual(self.client.get(f"/saved/{legacy.pk}/edit/").status_code, 422)

    def test_demo_mode_without_key(self):
        def demo_env(path=None):
            return {"SMARTCHEF_DEMO": "1"}
        with mock.patch.object(editor, "dotenv_values", demo_env):
            response = self.client.post(self.base + "/propose/", {"request": "табада", "language": "kk"}, follow=True)
        self.assertContains(response, "DEMO")
        self.assertContains(response, "(өзгертілген)")
