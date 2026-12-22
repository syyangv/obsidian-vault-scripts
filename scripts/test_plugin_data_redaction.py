"""Synthetic unit tests for shared plugin data.json redaction.

Uses temporary fixtures and FAKE_* dummy secrets only; never reads live plugin
data or credentials.
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
REDACTION_CONTRACT = HERE / "redaction_contract_cases.json"
sys.path.insert(0, str(HERE))
import plugin_data_redaction as redaction  # noqa: E402

FAKE_API_KEY = "FAKE_API_KEY_123"
FAKE_OAUTH_TOKEN = "FAKE_OAUTH_TOKEN_456"
FAKE_INLINE_BEARER = "FAKE_INLINE_BEARER_789"
FAKE_INLINE_QUERY = "FAKE_INLINE_QUERY_321"
FAKE_INLINE_PW = "FAKE_INLINE_PW_654"
FAKE_QUOTED_TOKEN = "FAKE_QUOTED_TOKEN_901"
FAKE_QUOTED_SECRET = "FAKE_QUOTED_SECRET_902"
FAKE_QUOTED_PASSWORD = "FAKE_QUOTED_PASSWORD 903! & punctuation"
FAKE_QUOTED_API_KEY = "FAKE_QUOTED_API_KEY_904"
FAKE_QUOTED_BEARER = "FAKE_QUOTED_BEARER_905"
FAKE_EDGE_VALUE = "FAKE_EDGE_LEAK_906"
FAKE_CLI_TOKEN = "FAKE_CLI_QUOTED_TOKEN_907"
FAKE_CLI_SECRET = "FAKE_CLI_QUOTED_SECRET_908"
FAKE_COLON_PW = "FAKE_COLON_PW_910"
FAKE_COLON_SUFFIX = "FAKE_COLON_SUFFIX_911"
FAKE_COLON_TOKEN_A = "FAKE_COLON_TOKEN_A_912"
FAKE_COLON_TOKEN_B = "FAKE_COLON_TOKEN_B_913"
FAKE_COLON_USER = "FAKE_COLON_USER_914"
FAKE_COLON_PW2 = "FAKE_COLON_PW2_915"
FAKE_URL_PW = "FAKE_URL_PW_916"
FAKE_URL_AT_PW = "FAKE_URL_AT_PW_917"
FAKE_ASSIGN_URL_PW = "FAKE_ASSIGN_URL_PW_920"
FAKE_ASSIGN_URL_TAIL = "FAKE_ASSIGN_URL_TAIL_921"
FAKE_PREFIX_TOKEN = "FAKE_prefix_token"
FAKE_PREFIX_PW = "FAKE_pw"
FAKE_A = "FAKE_a"
FAKE_B = "FAKE_b"
FAKE_Q = "FAKE_q"
FAKE_TOK = "FAKE_tok"
FORBIDDEN = (
    FAKE_API_KEY, FAKE_OAUTH_TOKEN, FAKE_INLINE_BEARER,
    FAKE_INLINE_QUERY, FAKE_INLINE_PW, FAKE_QUOTED_TOKEN,
    FAKE_QUOTED_SECRET, FAKE_QUOTED_PASSWORD, FAKE_QUOTED_API_KEY,
    FAKE_QUOTED_BEARER, FAKE_EDGE_VALUE, FAKE_CLI_TOKEN, FAKE_CLI_SECRET,
    FAKE_COLON_PW, FAKE_COLON_SUFFIX, FAKE_COLON_TOKEN_A,
    FAKE_COLON_TOKEN_B, FAKE_COLON_USER, FAKE_COLON_PW2,
    FAKE_URL_PW, FAKE_URL_AT_PW, FAKE_ASSIGN_URL_PW,
    FAKE_ASSIGN_URL_TAIL, FAKE_PREFIX_TOKEN, FAKE_PREFIX_PW,
    FAKE_A, FAKE_B, FAKE_Q, FAKE_TOK,
)


def _load_module(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


audit = _load_module("verify_task_plugins_under_test", "verify_task_plugins.py")
integrations = _load_module(
    "verify_vault_integrations_under_test", "verify_vault_integrations.py"
)


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _tasknotes_data() -> dict:
    return {
        "userFields": [{"key": "actualStart", "type": "date"}],
        "modalFieldsConfig": {"fields": [
            {"id": "actual-start", "enabled": True},
            {"id": "time-estimate", "enabled": False},
        ]},
        "excludedFolders": "Logistics/库存,Archive,看电视,知识库,个人整理",
        "showPomodoroInStatusBar": False,
        "showTrackedTasksInStatusBar": False,
        "apiToken": FAKE_OAUTH_TOKEN,
        "nested": {"webhookSecret": FAKE_API_KEY, "safeSetting": "keep-me"},
        "note": f"Authorization: Bearer {FAKE_INLINE_BEARER}",
    }


def _tasks_data() -> dict:
    return {
        "statusSettings": {"customStatuses": [
            {"symbol": "$", "type": "NON_TASK"},
            {"symbol": ">", "type": "NON_TASK"},
            {"symbol": "?", "type": "TODO"},
            {"symbol": "!", "type": "TODO"},
            {"symbol": "/", "type": "IN_PROGRESS"},
            {"symbol": "-", "type": "CANCELLED"},
        ]},
        "webhookToken": FAKE_OAUTH_TOKEN,
    }


SNIPPET_CSS = """
.tasknotes-status-bar.tasknotes-pomodoro-status,
.workspace-ribbon.mod-primary [aria-label*="pomodoro" i],
.workspace-ribbon.mod-primary [aria-label*="番茄"],
.date-time-picker-modal__time-field,
.date-time-picker-modal__time-input,
.tn-task-modal__time-estimate,
[data-field-id="time-estimate"],
.tasknotes-plugin .task-card__metadata-property--totalTrackedTime,
.tasknotes-plugin .task-card__metadata-property--timeEstimate,
.tasknotes-plugin [data-event-type="timeEntry"] { display: none !important; }
"""


class RedactionContractTests(unittest.TestCase):
    def test_local_redaction_contract(self):
        cases = json.loads(REDACTION_CONTRACT.read_bytes())
        for kind in ("text", "json"):
            self.assertTrue(cases[kind], f"No {kind} contract cases")
            for case in cases[kind]:
                with self.subTest(kind=kind, case=case["id"]):
                    if kind == "text":
                        actual = redaction.redact_text(case["input"])
                    else:
                        source_file = case.get("source_file", "data.json")
                        actual = redaction.redact_json(case["input"], source_file=source_file)
                    self.assertEqual(actual, case["expected"])

    def test_sibling_redaction_contract_has_identical_bytes(self):
        local = REDACTION_CONTRACT.read_bytes()
        sibling = (Path.home() / ".claude/skills/obsidian-update-guard/scripts"
                   / REDACTION_CONTRACT.name)
        if not sibling.parent.is_dir():
            self.skipTest("Sibling Guard scripts checkout is not present")
        self.assertEqual(local, sibling.read_bytes())


class PluginDataRedactionTests(unittest.TestCase):
    def test_redacts_secret_keys_inline_tokens_and_preserves_structural_fields(self):
        payload = {
            "userFields": [{"key": "actualStart", "type": "date"}],
            "modalFieldsConfig": {"fields": [{"id": "actual-start", "enabled": True}]},
            "uiShortcuts": {"hotkeys": [{"modifiers": [], "key": "K"}]},
            "apiToken": FAKE_OAUTH_TOKEN,
            "apiKey": FAKE_API_KEY,
            "nested": {"webhookSecret": FAKE_API_KEY, "safeSetting": "keep-me"},
            "private-key": FAKE_API_KEY,
            "access-key": FAKE_API_KEY,
            "authHeader": FAKE_OAUTH_TOKEN,
            "pat": FAKE_API_KEY,
            "pwd": FAKE_OAUTH_TOKEN,
            "key": FAKE_API_KEY,
            "refresh": FAKE_OAUTH_TOKEN,
            "note": f"Authorization: Bearer {FAKE_INLINE_BEARER}",
            "callback": f"https://example.test/cb?token={FAKE_INLINE_QUERY}&mode=ok",
            "dsn": f"postgres://user:{FAKE_INLINE_PW}@db.example.test/app",
            "echo": FAKE_API_KEY,
            "author": "keep-author",
        }
        redacted = redaction.redact_json(payload)
        self.assertEqual(redacted["userFields"][0], {"key": "actualStart", "type": "date"})
        self.assertEqual(redacted["modalFieldsConfig"]["fields"][0]["id"], "actual-start")
        self.assertEqual(redacted["uiShortcuts"]["hotkeys"][0]["key"], "K")
        self.assertEqual(redacted["nested"]["safeSetting"], "keep-me")
        self.assertEqual(redacted["author"], "keep-author")
        for key in (
            "apiToken", "apiKey", "private-key", "access-key", "authHeader",
            "pat", "pwd", "key", "refresh", "echo",
        ):
            self.assertEqual(redacted[key], redaction.REDACTED, key)
        self.assertEqual(redacted["nested"]["webhookSecret"], redaction.REDACTED)
        self.assertEqual(redacted["note"], "Authorization: <REDACTED>")
        self.assertEqual(
            redacted["callback"],
            "https://example.test/cb?token=<REDACTED>&mode=ok",
        )
        self.assertEqual(
            redacted["dsn"], "postgres://<REDACTED>@db.example.test/app"
        )
        rendered = json.dumps(redacted)
        for secret in FORBIDDEN:
            self.assertNotIn(secret, rendered)
        # Input object is not mutated.
        self.assertEqual(payload["apiToken"], FAKE_OAUTH_TOKEN)

    def test_redacts_quoted_inline_credentials(self):
        cases = {
            f'token="{FAKE_QUOTED_TOKEN}"': "token=<REDACTED>",
            f"secret='{FAKE_QUOTED_SECRET}'": "secret=<REDACTED>",
            f'password="{FAKE_QUOTED_PASSWORD}"': "password=<REDACTED>",
            f"api_key='{FAKE_QUOTED_API_KEY}'": "api_key=<REDACTED>",
            f'Authorization: Bearer "{FAKE_QUOTED_BEARER}"':
                "Authorization: <REDACTED>",
            f"Bearer '{FAKE_QUOTED_BEARER}'": "Bearer <REDACTED>",
        }
        for raw, expected in cases.items():
            redacted = redaction.redact_text(raw)
            self.assertEqual(redacted, expected)
            for secret in FORBIDDEN:
                self.assertNotIn(secret, redacted)
        payload = {
            "note": (
                f'token="{FAKE_QUOTED_TOKEN}" '
                f"secret='{FAKE_QUOTED_SECRET}' "
                f'password="{FAKE_QUOTED_PASSWORD}"'
            ),
            "api_key": f"api_key='{FAKE_QUOTED_API_KEY}'",
        }
        redacted_payload = redaction.redact_json(payload)
        rendered = json.dumps(redacted_payload)
        self.assertIn("<REDACTED>", rendered)
        for secret in FORBIDDEN:
            self.assertNotIn(secret, rendered)

    def test_redacts_unquoted_colon_credentials_with_at_and_url_userinfo(self):
        cases = {
            f"password:{FAKE_COLON_PW}@{FAKE_COLON_SUFFIX}":
                "password:<REDACTED>",
            f"token:{FAKE_COLON_TOKEN_A}:{FAKE_COLON_TOKEN_B}@{FAKE_COLON_SUFFIX}":
                "token:<REDACTED>",
            f"secret={FAKE_COLON_USER}:{FAKE_COLON_PW2}@{FAKE_COLON_SUFFIX}":
                "secret=<REDACTED>",
            f"https://user:{FAKE_URL_PW}@example.com/path":
                "https://<REDACTED>@example.com/path",
            f"https://user:{FAKE_URL_AT_PW}@part@example.com/path":
                "https://<REDACTED>@example.com/path",
        }
        for raw, expected in cases.items():
            redacted = redaction.redact_text(raw)
            self.assertEqual(redacted, expected)
            for secret in FORBIDDEN:
                self.assertNotIn(secret, redacted)
        payload = {
            "note": (
                f"password:{FAKE_COLON_PW}@{FAKE_COLON_SUFFIX} "
                f"token:{FAKE_COLON_TOKEN_A}:{FAKE_COLON_TOKEN_B}@{FAKE_COLON_SUFFIX} "
                f"secret={FAKE_COLON_USER}:{FAKE_COLON_PW2}@{FAKE_COLON_SUFFIX}"
            ),
            "callback": f"https://user:{FAKE_URL_PW}@example.com/path",
        }
        rendered = json.dumps(redaction.redact_json(payload))
        self.assertIn("example.com/path", rendered)
        for secret in FORBIDDEN:
            self.assertNotIn(secret, rendered)

    def test_verify_vault_integrations_cli_redacts_colon_password_with_at_in_paste_image_detail(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "Vault"
            obs = vault / ".obsidian"
            _write_json(obs / "appearance.json", {
                "cssTheme": "Minimal",
                "enabledCssSnippets": [],
            })
            _write_json(obs / "plugins/obsidian-paste-image-rename/data.json", {
                "excludeExtensionPattern": (
                    f"js|ts|css|json "
                    f"password:{FAKE_COLON_PW}@{FAKE_COLON_SUFFIX}"
                ),
                "apiKey": FAKE_API_KEY,
            })
            output = io.StringIO()
            with patch.object(integrations, "VAULT", vault), \
                 contextlib.redirect_stdout(output):
                rc = integrations.main()
            rendered = output.getvalue()
            self.assertEqual(rc, 1)
            self.assertIn("paste-image-rename code exclusion", rendered)
            self.assertIn(
                "password:<REDACTED>", rendered
            )
            for secret in (
                FAKE_COLON_PW, FAKE_COLON_SUFFIX, FAKE_API_KEY,
            ):
                self.assertNotIn(secret, rendered)

    def test_assigned_url_with_userinfo_redacts_whole_assignment(self):
        url = f"https://user:{FAKE_ASSIGN_URL_PW}@example.com/{FAKE_ASSIGN_URL_TAIL}"
        cases = {
            f"password={url}": "password=<REDACTED>",
            f"password:{url}": "password:<REDACTED>",
            f'token="{url}"': "token=<REDACTED>",
            f"secret='{url}'": "secret=<REDACTED>",
            f"Authorization: Bearer {url}": "Authorization: <REDACTED>",
            f"https://user:{FAKE_ASSIGN_URL_PW}@example.com/path":
                "https://<REDACTED>@example.com/path",
            "https://example.com/cb?token=FAKE_INLINE_QUERY_321&x=1":
                "https://example.com/cb?token=<REDACTED>&x=1",
        }
        for raw, expected in cases.items():
            redacted = redaction.redact_text(raw)
            self.assertEqual(redacted, expected)
            for secret in FORBIDDEN:
                self.assertNotIn(secret, redacted)
        payload = {
            "note": (
                f"password={url} token=\"{url}\" "
                f"secret='{url}'"
            ),
        }
        rendered = json.dumps(redaction.redact_json(payload))
        self.assertIn("<REDACTED>", rendered)
        self.assertNotIn(FAKE_ASSIGN_URL_TAIL, rendered)
        for secret in FORBIDDEN:
            self.assertNotIn(secret, rendered)

    def test_url_userinfo_with_assignment_like_text_and_query_at_boundaries(self):
        cases = {
            f"https://user:{FAKE_PREFIX_TOKEN}={FAKE_PREFIX_PW}@example.com/path":
                "https://<REDACTED>@example.com/path",
            f"https://user:{FAKE_A}@secret={FAKE_B}@example.com/path?token={FAKE_Q}":
                "https://<REDACTED>@example.com/path?token=<REDACTED>",
            f"https://example.com/@user?token={FAKE_TOK}&x=1":
                "https://example.com/@user?token=<REDACTED>&x=1",
            f"https://example.com/cb?email=u@example.com&token={FAKE_TOK}":
                "https://example.com/cb?email=u@example.com&token=<REDACTED>",
            f"https://example.com/cb?next=a@b&token={FAKE_TOK}":
                "https://example.com/cb?next=a@b&token=<REDACTED>",
        }
        for raw, expected in cases.items():
            redacted = redaction.redact_text(raw)
            self.assertEqual(redacted, expected)
            for secret in FORBIDDEN:
                self.assertNotIn(secret, redacted)
        payload = {"note": " ".join(cases)}
        rendered = json.dumps(redaction.redact_json(payload))
        self.assertIn("https://<REDACTED>@example.com/path", rendered)
        self.assertIn("https://example.com/@user?token=<REDACTED>&x=1", rendered)
        for secret in FORBIDDEN:
            self.assertNotIn(secret, rendered)

    def test_verify_vault_integrations_cli_redacts_assigned_url_in_paste_image_detail(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "Vault"
            obs = vault / ".obsidian"
            _write_json(obs / "appearance.json", {
                "cssTheme": "Minimal",
                "enabledCssSnippets": [],
            })
            assigned = (
                f"https://user:{FAKE_ASSIGN_URL_PW}"
                f"@example.com/{FAKE_ASSIGN_URL_TAIL}"
            )
            userinfo = (
                f"https://user:{FAKE_PREFIX_TOKEN}={FAKE_PREFIX_PW}"
                "@example.com/path"
            )
            _write_json(obs / "plugins/obsidian-paste-image-rename/data.json", {
                "excludeExtensionPattern": (
                    f"js|ts|css|json password={assigned} {userinfo}"
                ),
                "apiKey": FAKE_API_KEY,
            })
            output = io.StringIO()
            with patch.object(integrations, "VAULT", vault), \
                 contextlib.redirect_stdout(output):
                rc = integrations.main()
            rendered = output.getvalue()
            self.assertEqual(rc, 1)
            self.assertIn("paste-image-rename code exclusion", rendered)
            self.assertIn("password=<REDACTED>", rendered)
            self.assertIn("https://<REDACTED>@example.com/path", rendered)
            for secret in (
                FAKE_ASSIGN_URL_PW, FAKE_ASSIGN_URL_TAIL,
                FAKE_PREFIX_TOKEN, FAKE_PREFIX_PW, FAKE_API_KEY,
            ):
                self.assertNotIn(secret, rendered)

    def test_load_plugin_data_rejects_non_object_malformed_and_invalid_utf8(self):
        cases = [
            ("non_object_list", b"[]", "must be a JSON object"),
            ("non_object_string", b'"text"', "must be a JSON object"),
            ("non_object_number", b"123", "must be a JSON object"),
            ("non_object_null", b"null", "must be a JSON object"),
            ("malformed", f'{{"token":"{FAKE_EDGE_VALUE}"'.encode(),
             "not valid JSON"),
            ("invalid_utf8", b"\xff\xfe" + f'{{"token":"{FAKE_EDGE_VALUE}"}}'.encode(),
             "not valid UTF-8"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for name, raw, expected in cases:
                path = Path(tmp) / f"{name}.json"
                path.write_bytes(raw)
                with self.assertRaises(redaction.PluginDataError) as cm:
                    redaction.load_plugin_data(path)
                message = str(cm.exception)
                self.assertIn(expected, message)
                self.assertNotIn(FAKE_EDGE_VALUE, message)
                self.assertNotIn("\xff", message)
                self.assertNotIn("{", message)

    def test_verifiers_handle_non_object_malformed_and_invalid_utf8(self):
        cases = [
            ("non_object", b"[]"),
            ("malformed", f'{{"token":"{FAKE_EDGE_VALUE}"'.encode()),
            ("invalid_utf8",
             b"\xff\xfe" + f'{{"token":"{FAKE_EDGE_VALUE}"}}'.encode()),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for name, raw in cases:
                root = Path(tmp) / name
                tn_dir = root / ".obsidian/plugins/tasknotes"
                tasks_dir = root / ".obsidian/plugins/obsidian-tasks-plugin"
                app_json = root / ".obsidian/appearance.json"
                _write_json(tn_dir / "manifest.json", {"version": "4.2.0"})
                (tn_dir / "data.json").write_bytes(raw)
                _write_json(tasks_dir / "manifest.json", {"version": "7.10.0"})
                (tasks_dir / "data.json").write_bytes(raw)
                _write_json(app_json, {"enabledCssSnippets": []})

                with patch.object(audit, "TN_DIR", tn_dir), \
                     patch.object(audit, "TASKS_DIR", tasks_dir), \
                     patch.object(audit, "APP_JSON", app_json), \
                     patch.object(audit, "SNIPPET_FILE",
                                  root / ".obsidian/snippets/missing.css"), \
                     patch.object(audit, "TASK_VIEW_FILE",
                                  root / "missing-task-view.md"):
                    tn_rows = audit.audit_tasknotes()
                    task_rows = audit.audit_tasks_plugin()

                for rows, row_name in (
                    (tn_rows, "TaskNotes data.json readable"),
                    (task_rows, "Tasks data.json readable"),
                ):
                    row = next(r for r in rows if r[0] == row_name)
                    self.assertFalse(row[1], name)
                    self.assertNotIn(FAKE_EDGE_VALUE, row[2])

                vault = root / "Vault"
                obs = vault / ".obsidian"
                _write_json(obs / "appearance.json", {"enabledCssSnippets": []})
                for plugin in (
                    "tasknotes", "obsidian-tasks-plugin",
                    "obsidian-paste-image-rename", "lazy-plugins",
                ):
                    pdir = obs / "plugins" / plugin
                    pdir.mkdir(parents=True, exist_ok=True)
                    (pdir / "data.json").write_bytes(raw)

                auditor = integrations.IntegrationAuditor(vault)
                integration_rows = (
                    auditor.audit_pipeline_tasks()
                    + auditor.audit_pipeline_safeguards()
                )
                by_name = {r[0]: r for r in integration_rows}
                for row_name in (
                    "TaskNotes data.json", "Tasks plugin data.json",
                    "paste-image-rename data.json", "lazy-plugins data.json",
                ):
                    self.assertIn(row_name, by_name)
                    self.assertFalse(by_name[row_name][1], name)
                    self.assertNotIn(FAKE_EDGE_VALUE, by_name[row_name][2])
                rendered = repr(tn_rows + task_rows + integration_rows)
                self.assertNotIn(FAKE_EDGE_VALUE, rendered)

    def test_verify_vault_integrations_cli_redacts_quoted_paste_image_credential(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "Vault"
            obs = vault / ".obsidian"
            _write_json(obs / "appearance.json", {
                "cssTheme": "Minimal",
                "enabledCssSnippets": [],
            })
            _write_json(obs / "plugins/obsidian-paste-image-rename/data.json", {
                "excludeExtensionPattern": (
                    f'js|ts|css|json token="{FAKE_CLI_TOKEN}" '
                    f"secret='{FAKE_CLI_SECRET}'"
                ),
                "apiKey": FAKE_API_KEY,
            })
            output = io.StringIO()
            with patch.object(integrations, "VAULT", vault), \
                 contextlib.redirect_stdout(output):
                rc = integrations.main()
            rendered = output.getvalue()
            self.assertEqual(rc, 1)
            self.assertIn("paste-image-rename code exclusion", rendered)
            self.assertIn("<REDACTED>", rendered)
            for secret in (FAKE_CLI_TOKEN, FAKE_CLI_SECRET, FAKE_API_KEY):
                self.assertNotIn(secret, rendered)

    def test_load_plugin_data_returns_only_redacted_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            _write_json(path, {
                "apiKey": FAKE_API_KEY,
                "safeSetting": "keep-me",
                "note": f"Bearer {FAKE_INLINE_BEARER}",
                "callback": f"https://example.test/?token={FAKE_INLINE_QUERY}",
            })
            loaded = redaction.load_plugin_data(path)
            self.assertEqual(loaded["apiKey"], redaction.REDACTED)
            self.assertEqual(loaded["safeSetting"], "keep-me")
            self.assertEqual(loaded["note"], "Bearer <REDACTED>")
            self.assertIn("<REDACTED>", loaded["callback"])
            rendered = json.dumps(loaded)
            for secret in FORBIDDEN:
                self.assertNotIn(secret, rendered)
            # The fixture file itself is untouched.
            self.assertIn(FAKE_API_KEY, path.read_text(encoding="utf-8"))

    def test_verify_task_plugins_uses_redacted_data_with_same_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tn_dir = root / ".obsidian/plugins/tasknotes"
            tasks_dir = root / ".obsidian/plugins/obsidian-tasks-plugin"
            app_json = root / ".obsidian/appearance.json"
            snippet = root / ".obsidian/snippets/tasknotes-clean.css"
            task_view = root / "待办事项/任务视图.md"
            _write_json(tn_dir / "manifest.json", {"version": "4.2.0"})
            _write_json(tn_dir / "data.json", _tasknotes_data())
            _write_json(tasks_dir / "manifest.json", {"version": "7.10.0"})
            _write_json(tasks_dir / "data.json", _tasks_data())
            _write_json(app_json, {"enabledCssSnippets": ["tasknotes-clean"]})
            snippet.parent.mkdir(parents=True, exist_ok=True)
            snippet.write_text(SNIPPET_CSS, encoding="utf-8")
            task_view.parent.mkdir(parents=True, exist_ok=True)
            task_view.write_text("```tasks\nnot done\n```\n", encoding="utf-8")

            with patch.object(audit, "TN_DIR", tn_dir), \
                 patch.object(audit, "TASKS_DIR", tasks_dir), \
                 patch.object(audit, "APP_JSON", app_json), \
                 patch.object(audit, "SNIPPET_FILE", snippet), \
                 patch.object(audit, "TASK_VIEW_FILE", task_view):
                tn_rows = audit.audit_tasknotes()
                task_rows = audit.audit_tasks_plugin()

            self.assertTrue(all(ok for _, ok, _ in tn_rows), tn_rows)
            self.assertTrue(all(ok for _, ok, _ in task_rows), task_rows)
            self.assertIn("TaskNotes actualStart userField", {r[0] for r in tn_rows})
            self.assertIn("Tasks custom statuses intact", {r[0] for r in task_rows})
            rendered = repr(tn_rows) + repr(task_rows)
            for secret in FORBIDDEN:
                self.assertNotIn(secret, rendered)

    def test_verify_vault_integrations_uses_redacted_data_with_same_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            vault = Path(tmp) / "Vault"
            obs = vault / ".obsidian"
            _write_json(obs / "appearance.json", {
                "cssTheme": "Minimal",
                "enabledCssSnippets": ["tasknotes-clean"],
            })
            _write_json(obs / "plugins/tasknotes/data.json", _tasknotes_data())
            _write_json(obs / "plugins/obsidian-tasks-plugin/data.json", _tasks_data())
            _write_json(obs / "plugins/obsidian-paste-image-rename/data.json", {
                "excludeExtensionPattern": "js|ts|css|json",
                "apiKey": FAKE_API_KEY,
            })
            _write_json(obs / "plugins/lazy-plugins/data.json", {
                "desktop": {"plugins": {
                    "tasknotes": {
                        "startupType": "enabled",
                        "apiToken": FAKE_OAUTH_TOKEN,
                    },
                }},
            })
            snippet = obs / "snippets/tasknotes-clean.css"
            snippet.parent.mkdir(parents=True, exist_ok=True)
            snippet.write_text(SNIPPET_CSS, encoding="utf-8")

            auditor = integrations.IntegrationAuditor(vault)
            task_rows = auditor.audit_pipeline_tasks()
            safeguard_rows = auditor.audit_pipeline_safeguards()

            self.assertTrue(all(ok for _, ok, _ in task_rows), task_rows)
            self.assertTrue(all(ok for _, ok, _ in safeguard_rows), safeguard_rows)
            self.assertIn("TaskNotes actualStart userField", {r[0] for r in task_rows})
            self.assertIn("Tasks plugin custom statuses", {r[0] for r in task_rows})
            self.assertIn("paste-image-rename code exclusion",
                          {r[0] for r in safeguard_rows})
            self.assertIn("lazy-plugins dead plugin check",
                          {r[0] for r in safeguard_rows})
            rendered = repr(task_rows) + repr(safeguard_rows)
            for secret in FORBIDDEN:
                self.assertNotIn(secret, rendered)


if __name__ == "__main__":
    unittest.main(verbosity=2)
