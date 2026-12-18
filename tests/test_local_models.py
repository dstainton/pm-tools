"""Local-server discovery, recommendations, and optional installers."""

import os
import sys
import tempfile
import textwrap
import unittest
from argparse import Namespace
from io import StringIO
from unittest.mock import patch

import requests
import yaml

from commands import setup, update
from core import local_models, migrations, sources


SHIPPED = textwrap.dedent("""\
    config_version: 7
    model:
      endpoint: ""
      name: ""
      api_key: ""
    jira:
      base_url: "https://kept.atlassian.net"
      email: "pm@example.com"
    """)


def _ns(**kwargs):
    base = dict(
        path=None, site=None, email=None, token_env=None, token=None,
        project=None, model_endpoint=None, model_name=None,
        model_api_key=None, model_api_key_env=None, section=None,
        yes=False, open_browser=False)
    base.update(kwargs)
    return Namespace(**base)


class UrlTests(unittest.TestCase):
    def test_a_chat_url_is_rewritten_to_models(self):
        self.assertEqual(
            sources.models_url("http://127.0.0.1:8080/v1/chat/completions"),
            "http://127.0.0.1:8080/v1/models")
        self.assertEqual(
            sources.models_url("http://127.0.0.1:11434/v1"),
            "http://127.0.0.1:11434/v1/models")
        self.assertEqual(
            sources.models_url("http://127.0.0.1:13305/api/v1"),
            "http://127.0.0.1:13305/api/v1/models")

    def test_fetch_sends_a_bearer_token_when_one_is_set(self):
        class Resp:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {"data": [{"id": "qwen3.5:4b"}]}

        with patch("core.sources.requests.get", return_value=Resp()) as get:
            ids = sources.fetch_model_ids(
                "http://127.0.0.1:8080/v1/chat/completions",
                api_key="secret", timeout=2)
        self.assertEqual(ids, ["qwen3.5:4b"])
        self.assertEqual(get.call_args.args[0], "http://127.0.0.1:8080/v1/models")
        self.assertEqual(
            get.call_args.kwargs["headers"]["Authorization"], "Bearer secret")
        self.assertEqual(get.call_args.kwargs["timeout"], 2)

        with patch("core.sources.requests.get", return_value=Resp()) as get:
            sources.fetch_model_ids("http://127.0.0.1:11434/v1", api_key="")
        self.assertNotIn("Authorization", get.call_args.kwargs["headers"])


class RecommendTests(unittest.TestCase):
    def test_size_hint_matches_across_separators(self):
        chosen, note = local_models.recommend(
            ["qwen3.5:4b", "llama3.2"], local_models.DEFAULT_RECOMMENDATIONS, 16)
        self.assertEqual(chosen, "qwen3.5:4b")
        self.assertIn("4B", note)
        chosen, _note = local_models.recommend(
            ["Qwen/Qwen3.5-4B-GGUF", "other"],
            local_models.DEFAULT_RECOMMENDATIONS, 16)
        self.assertEqual(chosen, "Qwen/Qwen3.5-4B-GGUF")

    def test_an_alias_is_not_treated_as_a_size(self):
        chosen, note = local_models.recommend(
            ["qwen-local", "llama3.2"], local_models.DEFAULT_RECOMMENDATIONS, 16)
        self.assertIsNone(chosen)
        self.assertIn("None of the served", note)

    def test_a_larger_machine_prefers_the_larger_model(self):
        chosen, note = local_models.recommend(
            ["qwen3.5:4b", "Qwen4-35B-A3B-GGUF"],
            local_models.DEFAULT_RECOMMENDATIONS, 64)
        self.assertEqual(chosen, "Qwen4-35B-A3B-GGUF")
        self.assertIn("Qwen4", note)

    def test_conservative_recommendations(self):
        for ram, expected in [(32, "Qwen3.5-4B-FLM"), (8, "qwen3.5:2b"), (4, None)]:
            ids = ["Qwen4-35B-A3B-GGUF", "qwen3.5:2b", "Qwen3.5-4B-FLM"]
            self.assertEqual(local_models.recommend(ids, local_models.DEFAULT_RECOMMENDATIONS, ram)[0], expected)

    def test_ollama_qwen4_download_and_installed_memory_limits(self):
        provider = dict(endpoint=local_models.OLLAMA)
        standard, small = "qwen4:35b-a3b", "qwen3.5:2b"
        catalog = local_models.DEFAULT_RECOMMENDATIONS
        for ram, free, expected in [(60, 44, standard), (64, None, standard),
                                    (59, 48, small), (64, 43, small), (8, 4, small),
                                    (None, None, None), (4, 3, None)]:
            with self.subTest(ram=ram, free=free):
                hw = dict(ram=ram, free=free, npu=None)
                options = local_models.downloads(provider, hw)
                self.assertEqual(options[0][0] if options else None, expected)
                self.assertEqual(local_models.suggest([small, standard], catalog, hw)[0], expected)
                if expected == standard:
                    self.assertEqual(options, [(standard, 37), (small, 2)])
                else:
                    with self.assertRaises(ValueError):
                        local_models.pull(provider, standard, hw, False)
                self.assertEqual(local_models.downloads(provider, hw, True), [("embeddinggemma", 0.7)])

    def test_qwen4_recommendation_checks_the_whole_variant(self):
        variants = ["qwen4:35b-a3b-bf16", "qwen4:35b-a3b-gguf-bf16", "qwen4:35b-a3b-mlx-bf16",
                    "Qwen4-35B-A3B-GGUF-BF16", "qwen4:35b-a3b-unknown"]
        catalog = local_models.DEFAULT_RECOMMENDATIONS
        hw = dict(ram=128, free=120, npu=None)
        self.assertIsNone(local_models.recommend(variants, catalog, 128)[0])
        self.assertIsNone(local_models.suggest(variants, [dict(models=["qwen4"])], hw)[0])
        for name in ("qwen4:35b-a3b", "qwen4:35b-a3b-q4_K_M", "qwen4:latest", "Qwen4-35B-A3B-GGUF"):
            self.assertEqual(local_models.suggest(variants + [name], catalog, hw)[0], name)
        self.assertEqual(local_models.suggest(variants + ["qwen3.5:2b"], catalog, hw)[0], "qwen3.5:2b")

    def test_one_served_model_is_not_evidence_it_fits(self):
        chosen, _note = local_models.recommend(
            ["Qwen4-35B-A3B-GGUF"], local_models.DEFAULT_RECOMMENDATIONS, 16)
        self.assertIsNone(chosen)

    def test_unknown_memory_does_not_invent_a_size(self):
        chosen, note = local_models.recommend(
            ["qwen3.5:4b", "other"], local_models.DEFAULT_RECOMMENDATIONS, None)
        self.assertIsNone(chosen)
        self.assertIn("Could not read", note)
        chosen, note = local_models.recommend(["only"], [], None)
        self.assertIsNone(chosen)
        self.assertIn("Could not read", note)


class ProbeTests(unittest.TestCase):
    def test_failures_are_skipped_and_an_empty_list_counts(self):
        def fake(item, path, timeout=15):
            endpoint = item["endpoint"]
            api_key = local_models.expand_secret(item.get("api_key"))
            if "11434" in endpoint:
                if api_key != "secret":
                    raise requests.HTTPError("401")
                if path == "/api/tags":
                    return {"models": [{"name": "qwen3.5:4b"}]}
                return [{"id": "qwen3.5:4b"}]
            if "1234" in endpoint:
                return []
            raise requests.ConnectionError("down")

        endpoints = [
            {"name": "llama.cpp", "endpoint": "http://127.0.0.1:8080/v1"},
            {"name": "Ollama", "endpoint": "http://127.0.0.1:11434/v1",
             "api_key": "${ENV:LOCAL}"},
            {"name": "LM Studio", "endpoint": "http://127.0.0.1:1234/v1"},
        ]
        with patch("core.local_models._request", side_effect=fake), \
                patch.dict(os.environ, {"LOCAL": "secret"}):
            found = local_models.probe(endpoints, timeout=2)
        self.assertEqual([item["name"] for item in found], ["Ollama", "LM Studio"])
        self.assertEqual(found[0]["models"], ["qwen3.5:4b"])
        self.assertEqual(found[0]["api_key"], "${ENV:LOCAL}")
        self.assertEqual(found[1]["models"], [])


class HardwareTests(unittest.TestCase):
    def test_platforms_with_and_without_telemetry(self):
        for system, arch, gpu, expected in (
                ("Darwin", "arm64", "", "Lemonade"), ("Darwin", "x86_64", "", "Ollama"),
                ("Linux", "x86_64", "NVIDIA RTX", "Ollama"), ("Windows", "AMD64", "Radeon", "Lemonade"),
                ("Windows", "AMD64", "NVIDIA", "Ollama"), ("Linux", "x86_64", "Radeon", "Lemonade")):
            device = "amd_gpu" if gpu == "Radeon" else "nvidia_gpu"
            devices = {device: [dict(available=bool(gpu), name=gpu, vram_gb=8)]}
            with self.subTest(system=system, gpu=gpu), patch("platform.system", return_value=system), \
                    patch("platform.machine", return_value=arch), patch("shutil.which", return_value=None), \
                    patch.object(local_models, "windows_memory", return_value=(32, 18)):
                hw = local_models.hardware([dict(info=dict(devices=devices))])
                self.assertEqual(hw["preferred"], expected)
                if gpu:
                    self.assertIn("8 GB", hw["gpus"][0])
                if system == "Windows":
                    self.assertEqual((hw["ram"], hw["free"]), (32, 18))

    def test_lowmem_needs_catalogue_npu_and_available_memory(self):
        mid = "qwen4-lowmem-35b-a3b-FLM"
        provider = dict(endpoint=local_models.LEMONADE, available=[mid, "Qwen4-35B-A3B-GGUF"])
        hw = dict(npu="XDNA2", ram=32, free=16)
        self.assertEqual(local_models.downloads(provider, hw), [(mid, 38.4)])
        for change in [dict(npu=None), dict(free=10), dict(free=None)]:
            self.assertFalse(local_models.downloads(provider, dict(hw, **change)))
        self.assertFalse(local_models.downloads(dict(provider, available=[]), hw))
        self.assertEqual(local_models.downloads(provider, dict(hw, ram=64, free=48))[0][1], 37.1)

    def test_filters_uninstalled_and_remote_models(self):
        rows = [dict(id="a", downloaded=False), dict(id="local"), dict(id="my-cloud"),
                dict(id="other", recipe="cloud.openai"), dict(id="encoder", labels=["embeddings"])]
        with patch.object(local_models, "_request", side_effect=[dict(data=rows), dict(data=rows), {}]):
            server, = local_models.probe([dict(endpoint=local_models.LEMONADE)])
        self.assertEqual(server["available"], ["a"])
        self.assertEqual(server["models"], ["local"])
        self.assertEqual(server["embeddings"], ["encoder"])
        with patch.object(local_models, "_request", side_effect=[
                dict(data=[dict(id="proxy")]), dict(models=[dict(name="proxy", remote_host="remote")])]):
            self.assertFalse(local_models.probe([dict(endpoint=local_models.OLLAMA)])[0]["models"])

    def test_large_ollama_alias_is_available_but_never_recommended(self):
        provider = dict(name="Ollama", endpoint=local_models.OLLAMA)
        large = "qwen4:35b-a3b"
        for metadata in (dict(details=dict(quantization_level="BF16")), dict(size=114000000000)):
            tags = [dict(name=large, **metadata), dict(name="qwen3.5:2b")]
            replies = [dict(data=[dict(id=t["name"]) for t in tags]), dict(models=tags)]
            with patch.object(local_models, "_request", side_effect=replies):
                found = local_models.probe([provider])
            hw = dict(system="Linux", arch="x86_64", ram=64, free=50, npu=None, gpus=[], preferred="Ollama")
            with patch("sys.stdout", StringIO()) as out:
                setup._print_scan(found, hw, local_models.DEFAULT_RECOMMENDATIONS, {})
            self.assertIn(large, out.getvalue())
            self.assertNotIn(large + " (recommended)", out.getvalue())
            self.assertIn("qwen3.5:2b (recommended)", out.getvalue())

    def test_existing_hints_do_not_guarantee_fit(self):
        hw = dict(ram=64, free=19, npu=None)
        models = ["Qwen4-35B-A3B-GGUF", "Qwen4-LowMem-35B-A3B-FLM", "Qwen3.5-4B-FLM"]
        hints = [dict(min_gib=0, models=["qwen4"], note="Always fits")]
        name, note = local_models.suggest(models, hints, hw)
        self.assertEqual(name, models[-1])
        self.assertNotIn("Always fits", note)
        hw["npu"] = "XDNA2"
        self.assertEqual(local_models.suggest(models, hints, hw)[0], models[1])

    def test_pull_stays_on_loopback(self):
        with patch("requests.Session") as session:
            client = session.return_value.__enter__.return_value
            client.request.return_value.status_code = 200
            client.request.return_value.json.return_value = dict(status="success")
            hw = dict(npu=None, ram=64, free=48)
            local_models.pull(dict(endpoint=local_models.OLLAMA), "qwen3.5:2b", hw, False)
            self.assertEqual(client.request.call_args.args, ("POST", "http://127.0.0.1:11434/api/pull"))
            self.assertFalse(client.trust_env)
            self.assertFalse(client.request.call_args.kwargs["allow_redirects"])
            with self.assertRaises(ValueError):
                local_models._request(dict(endpoint="https://127.0.0.1.example/v1"), "/models")
            self.assertEqual(client.request.call_count, 1)


class InstallerTests(unittest.TestCase):
    def test_linux_ollama_uses_the_official_script(self):
        with patch("core.local_models.platform.system", return_value="Linux"):
            plan = local_models.installer("ollama")
        self.assertEqual(plan["display"], local_models.OLLAMA_INSTALL)
        self.assertIn("https://ollama.com/install.sh", plan["command"][-1])
        self.assertEqual(plan["docs"], "https://ollama.com/download")

    def test_linux_lemonade_uses_snap_when_it_is_installed(self):
        def which(name):
            return "/usr/bin/snap" if name == "snap" else None

        with patch("core.local_models.platform.system", return_value="Linux"), \
                patch("core.local_models.shutil.which", side_effect=which):
            plan = local_models.installer("lemonade")
        self.assertEqual(
            plan["command"], ["sudo", "snap", "install", "lemonade-server"])

    def test_linux_lemonade_without_snap_does_not_invent_a_command(self):
        with patch("core.local_models.platform.system", return_value="Linux"), \
                patch("core.local_models.shutil.which", return_value=None):
            plan = local_models.installer("lemonade")
        self.assertIsNone(plan["command"])
        self.assertIn("ppa:lemonade-team/stable", plan["display"])
        self.assertIn("lemonade-server.ai", plan["docs"])

    def test_a_missing_command_is_not_run(self):
        with patch("core.local_models.subprocess.run") as run:
            self.assertIsNone(local_models.run_install({"command": None}))
        run.assert_not_called()


class CatalogTests(unittest.TestCase):
    def test_the_template_matches_the_code_defaults(self):
        with open(migrations.bundled_template_path(), encoding="utf-8") as fh:
            data = yaml.safe_load(fh.read())
        self.assertEqual(data["config_version"], 7)
        self.assertEqual(data["model"]["endpoint"], local_models.SHIPPED_ENDPOINT)
        self.assertEqual(data["model"]["name"], local_models.SHIPPED_NAME)
        self.assertEqual(data["model"]["api_key"], "")
        self.assertEqual(
            data["local_models"]["endpoints"], local_models.DEFAULT_ENDPOINTS)
        self.assertEqual(
            data["local_models"]["recommendations"],
            local_models.DEFAULT_RECOMMENDATIONS)

    def test_a_missing_block_uses_the_code_defaults(self):
        got = local_models.settings({})
        self.assertEqual(got["endpoints"], local_models.DEFAULT_ENDPOINTS)
        custom = {"local_models": {
            "endpoints": [{"name": "Mine", "endpoint": "http://x/v1"}],
            "recommendations": [],
        }}
        got = local_models.settings(custom)
        self.assertEqual(got["endpoints"][0]["name"], "Mine")
        self.assertEqual(got["recommendations"], local_models.DEFAULT_RECOMMENDATIONS)

    def test_version_6_gains_the_catalog_and_an_api_key(self):
        text = "config_version: 6\nmodel:\n  timeout: 600\njira:\n  project: APS\n"
        updated = migrations.apply_migrations(text, migrations.MIGRATIONS, 7)
        data = yaml.safe_load(updated)
        self.assertEqual(migrations.read_version(updated), 7)
        self.assertEqual(data["model"]["api_key"], "")
        self.assertEqual(data["model"]["timeout"], 600)
        self.assertEqual(
            data["local_models"]["endpoints"], local_models.DEFAULT_ENDPOINTS)
        self.assertEqual(
            data["local_models"]["recommendations"],
            local_models.DEFAULT_RECOMMENDATIONS)
        again = migrations.apply_migrations(updated, migrations.MIGRATIONS, 7)
        self.assertEqual(again, updated)

    def test_an_existing_catalog_and_key_are_not_replaced(self):
        text = textwrap.dedent("""\
            config_version: 6
            model:
              endpoint: "http://custom/v1/chat/completions"
              name: "mine"
              api_key: "keep-me"
            local_models:
              endpoints:
                - name: "Mine"
                  endpoint: "http://custom/v1"
            """)
        updated = migrations.to_version_7(text)
        self.assertEqual(updated.count("local_models:"), 1)
        self.assertEqual(updated.count('api_key: "keep-me"'), 1)
        self.assertIn("http://custom/v1", updated)
        self.assertNotIn("11434", updated)
        self.assertEqual(migrations.read_version(updated), 7)
        again = migrations.to_version_7(updated)
        self.assertEqual(again.count("local_models:"), 1)

    def test_update_preview_hides_model_settings_and_key_references(self):
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "config.yaml")
            original = SHIPPED.replace('api_key: ""', 'api_key: "${ENV:LOCAL_KEY}"').replace(
                'name: ""', 'name: "qwen"')
            path.write_text(original, encoding="utf-8")
            before = path.read_bytes()
            with patch.dict(os.environ, LOCAL_KEY="super-secret"), patch("sys.stdout", new_callable=StringIO) as out:
                update.upgrade_config(str(path), dry_run=True)
            shown = out.getvalue()
            self.assertIn("Would update", shown)
            for value in ("super-secret", "LOCAL_KEY", "qwen"):
                self.assertNotIn(value, shown)
            self.assertEqual(path.read_bytes(), before)


class SetupTests(unittest.TestCase):
    def _run(self, path, answers, probe_results, **kwargs):
        prompts = iter(answers)

        def ask(_prompt):
            return next(prompts)

        out = StringIO()
        install = patch("commands.setup.local_models.run_install", return_value=0)
        with patch("commands.setup._tty", return_value=True), \
                patch("commands.setup.local_models.probe", side_effect=probe_results), \
                patch("commands.setup.local_models.memory_gib", return_value=16), \
                patch("commands.setup._ask", side_effect=ask), \
                patch("webbrowser.open") as browser, \
                patch("sys.stdout", out), \
                install as run_install:
            setup.run(_ns(path=path, **kwargs))
        browser.assert_not_called()
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        return text, out.getvalue(), run_install

    def test_first_scan_does_not_create_settings(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(local_models, "probe", return_value=[]), \
                patch("commands.setup._tty", return_value=True), patch("commands.setup._ask", return_value=""), \
                patch("sys.stdout", StringIO()):
            setup.run(_ns(path=os.path.join(folder, "config.yaml"), section="model"))
            self.assertEqual(os.listdir(folder), [])

    def test_separate_evidence_authorization_and_no_key_transfer(self):
        server = dict(endpoint=local_models.LEMONADE, name="Lemonade", models=["Qwen3.5-4B-FLM"],
                      embeddings=["embed-gemma-300m-FLM"])
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.yaml")
            original = SHIPPED.replace('api_key: ""', 'api_key: "secret"')
            for answers in ([""], ["1", "1", "", "no"], ["e", "1", "1", "yes", "no"]):
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(original)
                text, shown, _ = self._run(path, answers, [[server]], section="model")
                self.assertEqual(text, original)
                self.assertNotIn("secret", shown)
            text, _, _ = self._run(path, ["1", "1", "", "yes"], [[server]], section="model")
            chat = yaml.safe_load(text)["model"]
            self.assertEqual(chat["api_key"], "")
            self.assertTrue(chat["server_sampling"])
            for decision in ("", "yes"):
                text, _, _ = self._run(path, ["e", "1", "1", decision, "yes"], [[server]], section="model")
                data = yaml.safe_load(text)
                self.assertEqual(data["model"], chat)
                self.assertEqual(data["knowledge"]["allow_embeddings"], decision == "yes")
                self.assertEqual(data["classification"]["endpoint"], local_models.LEMONADE + "/embeddings")
            text, _, _ = self._run(path, ["off", "yes"], [[]], section="model")
            self.assertFalse(yaml.safe_load(text)["knowledge"]["allow_embeddings"])
            self.assertFalse(yaml.safe_load(text)["model"]["endpoint"])

    def test_ollama_large_download_needs_separate_approval(self):
        server = dict(name="Ollama", endpoint=local_models.OLLAMA, models=[])
        hw = dict(ram=64, free=48)
        with patch.object(setup, "_ask", side_effect=["1", "y"]), patch.object(local_models, "pull") as pull, \
                patch("sys.stdout", StringIO()) as out:
            self.assertIsNone(setup._select_model(server, hw, False))
            pull.assert_not_called()
            self.assertIn("qwen4:35b-a3b  download about 37 GB (suggested download)", out.getvalue())
            self.assertIn("temporary space", out.getvalue())

    def test_pull_requires_approval_and_visible_installation_before_save(self):
        server = dict(endpoint=local_models.LEMONADE, name="Lemonade", models=[], available=["Qwen3.5-2B-GGUF"])
        with tempfile.TemporaryDirectory() as folder, patch.object(local_models, "pull") as pull:
            path = os.path.join(folder, "config.yaml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(SHIPPED)
            text, shown, _ = self._run(path, ["1", "1", "y"], [[server]], section="model")
            self.assertIn("2.01 GB", shown)
            server["sizes"] = {"Qwen3.5-2B-GGUF": 2.4}
            self.assertIn("2.4 GB", self._run(path, ["1", "1", "no"], [[server]], section="model")[1])
            self.assertEqual(text, SHIPPED)
            pull.assert_not_called()
            text, _, _ = self._run(path, ["1", "1", "yes"], [[server], []], section="model")
            self.assertEqual(text, SHIPPED)
            installed = dict(server, models=["Qwen3.5-2B-GGUF"])
            text, _, _ = self._run(path, ["1", "1", "yes", "", "yes"],
                                   [[server], [installed]], section="model")
            self.assertEqual(yaml.safe_load(text)["model"]["name"], "Qwen3.5-2B-GGUF")

    @patch.dict(os.environ, LOCAL_KEY="super-secret")
    def test_a_choice_writes_the_endpoint_name_and_key(self):
        found = [{
            "name": "Ollama",
            "endpoint": "http://127.0.0.1:11434/v1",
            "api_key": "",
            "models": ["qwen3.5:4b", "llama3.2"],
        }]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.yaml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(SHIPPED)
            text, shown, run_install = self._run(
                path, ["1", "1", "LOCAL_KEY", "yes"], [found], section="model")
        run_install.assert_not_called()
        self.assertIn(
            'endpoint: "http://127.0.0.1:11434/v1/chat/completions"', text)
        self.assertIn('name: "qwen3.5:4b"', text)
        self.assertIn('api_key: "${ENV:LOCAL_KEY}"', text)
        self.assertNotIn("super-secret", shown)
        self.assertIn("recommended", shown)
        self.assertIn("https://kept.atlassian.net", text)

    def test_yes_runs_the_installer_and_a_short_answer_does_not(self):
        found = [{
            "name": "Ollama",
            "endpoint": "http://127.0.0.1:11434/v1",
            "api_key": "${ENV:LOCAL_KEY}",
            "models": ["qwen3.5:4b"],
        }]
        plan = {
            "name": "Ollama",
            "command": ["echo", "ollama"],
            "display": "curl -fsSL https://ollama.com/install.sh | sh",
            "docs": "https://ollama.com/download",
            "after": "then ollama serve",
        }
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.yaml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(SHIPPED)
            with patch("commands.setup.local_models.installer", return_value=plan):
                text, _shown, run_install = self._run(
                    path, ["i", "1", "y"], [[], found], section="model")
            self.assertEqual(text, SHIPPED)
            run_install.assert_not_called()

            with open(path, "w", encoding="utf-8") as fh:
                fh.write(SHIPPED)
            with patch("commands.setup.local_models.installer", return_value=plan):
                text, shown, run_install = self._run(
                    path, ["i", "1", "yes", "1", "1", "", "yes"], [[], found], section="model")
        run_install.assert_called_once()
        self.assertIn(
            'endpoint: "http://127.0.0.1:11434/v1/chat/completions"', text)
        self.assertIn('name: "qwen3.5:4b"', text)
        self.assertIn('api_key: "${ENV:LOCAL_KEY}"', text)
        self.assertIn("https://ollama.com/install.sh", shown)
        self.assertNotIn("LOCAL_KEY=", shown)

    def test_a_noninteractive_scan_does_not_install_or_write(self):
        found = [{
            "name": "Ollama",
            "endpoint": "http://127.0.0.1:11434/v1",
            "api_key": "",
            "models": ["qwen3.5:4b"],
        }]
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.yaml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(SHIPPED)
            out = StringIO()
            with patch("commands.setup._tty", return_value=False), \
                    patch("commands.setup.local_models.probe", return_value=found), \
                    patch("commands.setup.local_models.memory_gib", return_value=16), \
                    patch("commands.setup.local_models.run_install") as install, \
                    patch("sys.stdout", out):
                setup.run(_ns(path=path, section="model"))
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            install.assert_not_called()
            self.assertEqual(text, SHIPPED)
            shown = out.getvalue()
            self.assertIn("Ollama", shown)
            self.assertIn("qwen3.5:4b", shown)
            self.assertNotIn("Type yes", shown)

            out = StringIO()
            with patch("commands.setup._tty", return_value=False), \
                    patch("commands.setup.local_models.probe", return_value=[]), \
                    patch("commands.setup.local_models.memory_gib", return_value=None), \
                    patch("commands.setup.local_models.run_install") as quiet, \
                    patch("sys.stdout", out):
                setup.run(_ns(path=path, section="model"))
            quiet.assert_not_called()
            self.assertIn("Did not install", out.getvalue())

    def test_yes_does_not_install_when_nothing_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.yaml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(SHIPPED)
            out = StringIO()
            with patch("commands.setup._tty", return_value=True), \
                    patch("commands.setup.local_models.probe", return_value=[]), \
                    patch("commands.setup.local_models.memory_gib", return_value=None), \
                    patch("commands.setup.local_models.run_install") as install, \
                    patch("sys.stdout", out):
                setup.run(_ns(path=path, section="model", yes=True))
        install.assert_not_called()
        self.assertIn("Did not install", out.getvalue())

    def test_flags_replace_the_shipped_default_and_keep_a_custom_endpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.yaml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(SHIPPED)
            with patch("commands.setup.sources.fetch_model_ids", return_value=["qwen3.5:4b"]), \
                    patch("sys.stdout", StringIO()):
                setup.run(_ns(
                    path=path, yes=True,
                    model_endpoint="http://127.0.0.1:1234/v1",
                    model_name="qwen3.5:4b",
                    model_api_key_env="LOCAL_KEY"))
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertIn(
                'endpoint: "http://127.0.0.1:1234/v1/chat/completions"', text)
            self.assertIn('name: "qwen3.5:4b"', text)
            self.assertIn('api_key: "${ENV:LOCAL_KEY}"', text)
            self.assertNotIn('name: ""', text)

            custom = text.replace(
                'endpoint: "http://127.0.0.1:1234/v1/chat/completions"',
                'endpoint: "http://custom/v1/chat/completions"')
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(custom)
            with patch("commands.setup.sources.fetch_model_ids", return_value=[]), \
                    patch("sys.stdout", StringIO()):
                setup.run(_ns(
                    path=path, yes=True,
                    model_endpoint="http://127.0.0.1:1234/v1",
                    model_name="other"))
            with open(path, encoding="utf-8") as fh:
                kept = fh.read()
        self.assertIn("http://custom/v1/chat/completions", kept)
        self.assertIn('name: "qwen3.5:4b"', kept)

    def test_jira_section_does_not_probe_or_open_a_browser(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "config.yaml")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(SHIPPED)
            with patch("commands.setup.local_models.probe") as probe, \
                    patch("webbrowser.open") as browser, \
                    patch("sys.stdout", StringIO()):
                setup.run(_ns(path=path, section="jira", yes=True))
        probe.assert_not_called()
        browser.assert_not_called()

    def test_setup_help_mentions_the_installers_and_the_key(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        proc = subprocess_run(root)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Ollama", proc.stdout)
        self.assertIn("Lemonade", proc.stdout)
        self.assertIn("--model-api-key", proc.stdout)


def subprocess_run(root):
    import subprocess
    return subprocess.run(
        [sys.executable, os.path.join(root, "pm.py"), "setup", "--help", "--advanced"],
        capture_output=True, text=True, encoding="utf-8", timeout=30)


if __name__ == "__main__":
    unittest.main()
