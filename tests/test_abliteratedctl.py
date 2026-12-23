import json
import os
import tempfile
import unittest
from pathlib import Path

from abliteratedctl import catalog
from abliteratedctl.notebook_template import build_notebook
from abliteratedctl.opencode_config import (
    remove_provider_from_text,
    render_provider_block,
    replace_provider_in_text,
)


class CatalogTests(unittest.TestCase):
    def test_catalog_required_fields(self):
        keys = set()
        aliases = set()
        for model in catalog.list_models():
            self.assertIn("key", model)
            self.assertNotIn(model["key"], keys)
            keys.add(model["key"])
            for field in ("name", "family", "base", "quant", "ollama_alias", "default_context", "max_context", "backends", "best_for"):
                self.assertIn(field, model, model["key"])
            self.assertLessEqual(model["default_context"], model["max_context"])
            alias = model.get("ollama_alias")
            if alias:
                self.assertNotIn(alias, aliases)
                aliases.add(alias)
            for backend in model.get("backends") or []:
                self.assertIn(backend, ("kaggle", "local", "reference"))
            sources = model.get("sources") or []
            self.assertTrue(sources, f"{model['key']} needs at least one source URL")
            for source in sources:
                self.assertTrue(str(source).startswith("https://"), f"{model['key']} has invalid source {source}")

    def test_default_model_exists(self):
        model = catalog.get_model(catalog.DEFAULT_MODEL)
        self.assertEqual(model["key"], catalog.DEFAULT_MODEL)


class NotebookTests(unittest.TestCase):
    def test_kaggle_notebooks_compile(self):
        for model in catalog.list_models():
            if "kaggle" not in (model.get("backends") or []):
                continue
            nb = build_notebook(
                model,
                token="secret-token",
                context=model["default_context"],
                alias=model["ollama_alias"],
                alias_mtp=model.get("ollama_alias_mtp"),
                use_mtp=bool(model.get("prefer_mtp")),
            )
            src = "".join(nb["cells"][2]["source"])
            compile(src, model["key"], "exec")
            self.assertNotIn("__PROXY_TOKEN__", src)
            self.assertNotIn("__CONFIG_B64__", src)
            self.assertIn("secret-token", src)
            self.assertIn("admin/restart", src)


class OpenCodeConfigTests(unittest.TestCase):
    def sample_config(self):
        return json.dumps(
            {
                "$schema": "https://opencode.ai/config.json",
                "providers": {
                    "other": {"name": "Other", "settings": {"baseURL": "http://example.invalid/v1"}},
                    "kaggle": {"name": "Old", "settings": {"baseURL": "http://old.invalid/v1"}},
                },
            },
            indent=2,
        ) + "\n"

    def test_replace_and_remove_provider(self):
        cfg = {
            "opencode": {
                "config_file": "~/.config/opencode/opencode.json",
                "kaggle_token_file": "~/.config/opencode/kaggle-token",
                "kaggle_provider": "kaggle",
                "local_provider": "local",
            }
        }
        model = catalog.get_model("qwen38-27b-abliterated")
        text = self.sample_config()
        block = render_provider_block(
            cfg,
            provider_name="kaggle",
            backend="kaggle",
            model=model,
            base_url="https://tunnel.example",
            model_id=model["ollama_alias"],
            context=model["default_context"],
        )
        updated = replace_provider_in_text(text, "kaggle", block)
        data = json.loads(updated)
        self.assertEqual(data["providers"]["kaggle"]["settings"]["baseURL"], "https://tunnel.example/v1")
        self.assertIn("other", data["providers"])
        self.assertNotIn("Old", updated)
        removed, ok = remove_provider_from_text(updated, "kaggle")
        self.assertTrue(ok)
        data2 = json.loads(removed)
        self.assertNotIn("kaggle", data2["providers"])
        self.assertIn("other", data2["providers"])

    def test_insert_provider_when_missing(self):
        cfg = {
            "opencode": {
                "config_file": "~/.config/opencode/opencode.json",
                "kaggle_token_file": "~/.config/opencode/kaggle-token",
                "kaggle_provider": "kaggle",
                "local_provider": "local",
            }
        }
        model = catalog.get_model("qwen35-4b-heretic")
        text = json.dumps({"providers": {"other": {"name": "Other"}}}, indent=2) + "\n"
        block = render_provider_block(
            cfg,
            provider_name="local",
            backend="local",
            model=model,
            base_url="http://127.0.0.1:11435",
            model_id=model["ollama_alias"],
            context=32768,
        )
        updated = replace_provider_in_text(text, "local", block)
        data = json.loads(updated)
        self.assertIn("local", data["providers"])
        self.assertIn("other", data["providers"])
        self.assertEqual(data["providers"]["local"]["settings"]["apiKey"], "ollama")


if __name__ == "__main__":
    unittest.main()
