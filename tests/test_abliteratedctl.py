import json
import os
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from abliteratedctl import catalog
from abliteratedctl.kaggle_backend import cmd_track
from abliteratedctl.notebook_template import build_notebook
from abliteratedctl.opencode_config import (
    remove_provider_from_text,
    render_provider_block,
    replace_provider_in_text,
)
from abliteratedctl.time_limits import resolve_time_limits, validate_limit
from abliteratedctl.util import DEFAULT_CONFIG, KAGGLE_MAX_SESSION_SECONDS, format_duration, parse_duration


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


class TimeLimitTests(unittest.TestCase):
    def test_parse_and_format_duration(self):
        self.assertEqual(parse_duration("12h"), 43200)
        self.assertEqual(parse_duration("11h45m"), 42300)
        self.assertEqual(parse_duration("30m"), 1800)
        self.assertEqual(parse_duration("1h30m"), 5400)
        self.assertEqual(parse_duration("1800"), 1800)
        self.assertEqual(format_duration(42300), "11h45m")
        self.assertEqual(format_duration(1800), "30m")
        with self.assertRaises(ValueError):
            parse_duration("soon")
        with self.assertRaises(ValueError):
            parse_duration("0")

    def test_default_limits_match_kaggle_caps(self):
        kcfg = DEFAULT_CONFIG["kaggle"]
        self.assertEqual(kcfg["timeout_seconds"], KAGGLE_MAX_SESSION_SECONDS)
        self.assertLess(kcfg["max_runtime_seconds"], kcfg["timeout_seconds"])
        self.assertEqual(kcfg["idle_limit_seconds"], 1800)
        self.assertEqual(kcfg["scheduler_timeout_seconds"], 7200)
        self.assertEqual(DEFAULT_CONFIG["local"]["load_timeout_seconds"], 1200)

    def test_validate_limit_rejects_above_kaggle_cap_and_timeout(self):
        self.assertIsNotNone(validate_limit("timeout_seconds", 43201, {}))
        self.assertIsNotNone(validate_limit("max_runtime_seconds", 40000, {"timeout_seconds": 36000}))
        self.assertIsNone(validate_limit("max_runtime_seconds", 42300, {"timeout_seconds": 43200}))

    def test_resolve_noninteractive_updates_config(self):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        args = Namespace(
            kernel_timeout="6h",
            max_runtime="5h30m",
            idle_limit="45m",
            scheduler_timeout="30m",
            load_timeout=None,
            no_input=True,
        )
        with patch("abliteratedctl.time_limits.save_config") as save:
            self.assertTrue(resolve_time_limits(cfg, "kaggle", args))
            save.assert_called_once()
        self.assertEqual(cfg["kaggle"]["timeout_seconds"], 21600)
        self.assertEqual(cfg["kaggle"]["max_runtime_seconds"], 19800)
        self.assertEqual(cfg["kaggle"]["idle_limit_seconds"], 2700)
        self.assertEqual(cfg["kaggle"]["scheduler_timeout_seconds"], 1800)

    def test_resolve_rejects_invalid_override(self):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        args = Namespace(
            kernel_timeout="13h",
            max_runtime=None,
            idle_limit=None,
            scheduler_timeout=None,
            load_timeout=None,
            no_input=True,
        )
        with patch("abliteratedctl.time_limits.save_config") as save:
            self.assertFalse(resolve_time_limits(cfg, "kaggle", args))
            save.assert_not_called()

    def test_resolve_prompts_for_every_kaggle_limit_on_tty(self):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        args = Namespace(
            kernel_timeout=None,
            max_runtime=None,
            idle_limit=None,
            scheduler_timeout=None,
            load_timeout=None,
            no_input=False,
        )
        class Tty:
            def isatty(self):
                return True
        with (
            patch("abliteratedctl.time_limits.sys.stdin", Tty()),
            patch("builtins.input", side_effect=["6h", "5h30m", "45m", "30m"]),
            patch("abliteratedctl.time_limits.save_config") as save,
        ):
            self.assertTrue(resolve_time_limits(cfg, "kaggle", args))
            save.assert_called_once()
        self.assertEqual(cfg["kaggle"]["timeout_seconds"], 21600)
        self.assertEqual(cfg["kaggle"]["max_runtime_seconds"], 19800)
        self.assertEqual(cfg["kaggle"]["idle_limit_seconds"], 2700)
        self.assertEqual(cfg["kaggle"]["scheduler_timeout_seconds"], 1800)


class TrackerTests(unittest.TestCase):
    def test_track_exits_ready_after_provider_sync(self):
        state = {
            "status": "READY",
            "ready": True,
            "tunnel_url": "https://example.opentunnel.xyz",
            "provider_url": "https://example.opentunnel.xyz/v1",
        }
        with (
            patch("abliteratedctl.kaggle_backend.load_state", return_value=state),
            patch("abliteratedctl.kaggle_backend.watcher_pid", return_value=None),
            patch("abliteratedctl.kaggle_backend.time.sleep") as sleep,
            patch("builtins.print") as printed,
        ):
            rc = cmd_track({}, Namespace(interval=1, timeout=None))
            sleep.assert_not_called()
        output = "\n".join(str(call.args[0]) for call in printed.call_args_list if call.args)
        self.assertEqual(rc, 0)
        self.assertIn("READY tunnel=https://example.opentunnel.xyz", output)

    def test_track_waits_until_ready(self):
        queued = {"status": "QUEUED", "ready": False, "tunnel_url": None, "provider_url": None}
        ready = {
            "status": "READY",
            "ready": True,
            "tunnel_url": "https://example.opentunnel.xyz",
            "provider_url": "https://example.opentunnel.xyz/v1",
        }
        with (
            patch("abliteratedctl.kaggle_backend.load_state", side_effect=[queued, ready]),
            patch("abliteratedctl.kaggle_backend.watcher_pid", return_value=123),
            patch("abliteratedctl.kaggle_backend.time.sleep") as sleep,
            patch("builtins.print"),
        ):
            rc = cmd_track({}, Namespace(interval=2, timeout=None))
            sleep.assert_called_once_with(2)
        self.assertEqual(rc, 0)

    def test_track_fails_when_watcher_dies(self):
        queued = {"status": "QUEUED", "ready": False, "tunnel_url": None, "provider_url": None}
        with (
            patch("abliteratedctl.kaggle_backend.load_state", return_value=queued),
            patch("abliteratedctl.kaggle_backend.watcher_pid", return_value=None),
            patch("abliteratedctl.kaggle_backend.tail_text", return_value="watch log tail"),
            patch("builtins.print") as printed,
        ):
            rc = cmd_track({}, Namespace(interval=1, timeout=None))
        output = "\n".join(str(call.args[0]) for call in printed.call_args_list if call.args)
        self.assertEqual(rc, 1)
        self.assertIn("FAILURE watcher pid=missing is not running", output)
        self.assertIn("watch log tail", output)

    def test_track_fails_on_terminal_status(self):
        failed = {"status": "ERROR", "ready": False, "tunnel_url": None, "provider_url": None}
        with (
            patch("abliteratedctl.kaggle_backend.load_state", return_value=failed),
            patch("abliteratedctl.kaggle_backend.watcher_pid", return_value=123),
            patch("abliteratedctl.kaggle_backend.tail_text", return_value=""),
            patch("builtins.print") as printed,
        ):
            rc = cmd_track({}, Namespace(interval=1, timeout=None))
        output = "\n".join(str(call.args[0]) for call in printed.call_args_list if call.args)
        self.assertEqual(rc, 1)
        self.assertIn("FAILURE terminal status=ERROR", output)

    def test_track_rejects_invalid_timeout(self):
        with patch("builtins.print") as printed:
            rc = cmd_track({}, Namespace(interval=1, timeout="soon"))
        output = "\n".join(str(call.args[0]) for call in printed.call_args_list if call.args)
        self.assertEqual(rc, 1)
        self.assertIn("invalid --timeout", output)


if __name__ == "__main__":
    unittest.main()
