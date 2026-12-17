"""Inbox failure boundaries. All paths and Jira responses are synthetic."""

import io
import json
import os
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import requests

from commands import inbox
from core import writes


class InboxStorageTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cfg = {"state": {"local_path": folder.name},
                    "jira": {"project": "TEST"}, "workstreams": []}
        self.path = self.root / "inbox.json"
        self.args = Namespace(target=1, yes=True)
        self.output = io.StringIO()
        output = redirect_stdout(self.output)
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def capture(self):
        inbox.run_note(self.cfg, Namespace(text=["private fixture"]))

    def failure(self, call, message):
        with self.assertRaisesRegex(SystemExit, message) as error:
            call()
        self.assertNotIn("private fixture", str(error.exception))
        self.assertNotIn("secret", str(error.exception))

    def test_first_capture_then_shared_edit_drop_and_capture(self):
        self.capture()
        original = self.path.read_bytes()
        shared = self.root / "shared"
        shared.mkdir()
        self.cfg["state"]["shared_path"] = str(shared)
        path = shared / "inbox.json"
        store = {"next": 8, "extra": [1], "notes": [
            {"n": 1, "text": "one", "metadata": {"source": "local"}},
            {"n": 5, "text": "old", "dropped": True}]}
        path.write_text(json.dumps(store), encoding="utf-8")
        inbox.run_inbox(self.cfg, Namespace(action="edit", target=1, title="edit"))
        inbox._drop(self.cfg, self.args)
        self.capture()
        saved = inbox._load(self.cfg)
        self.assertEqual(saved["extra"], [1])
        self.assertEqual(saved["next"], 9)
        self.assertEqual(saved["notes"][0], dict(store["notes"][0], title="edit", dropped=True))
        self.assertEqual(saved["notes"][1], store["notes"][1])
        self.assertEqual(saved["notes"][2]["n"], 8)
        self.assertEqual(self.path.read_bytes(), original)

    def test_bad_encoding_json_or_shape_never_reinitializes(self):
        record = {"n": 1, "text": "private fixture"}
        bad = [b'', b'\xff', b'{"notes":', b'{"notes":[],"next":1,"next":2}',
               b'{"next":1,"notes":[],"extra":NaN}', b'[]', b'null', b'{}',
               b'{"next":true,"notes":[]}', b'{"next":1,"notes":{}}']
        for notes in ([None], [record, record], [dict(record, n=True)],
                      [dict(record, n=0)], [dict(record, n=2)], [dict(record, text=None)],
                      [dict(record, dropped="false")], [dict(record, at=3)]):
            bad.append(json.dumps({"next": 2, "notes": notes}).encode())
        for data in bad:
            with self.subTest(data=data):
                self.path.write_bytes(data)
                self.failure(self.capture, "Invalid inbox.json")
                self.assertEqual(self.path.read_bytes(), data)
        self.assertNotIn("Captured", self.output.getvalue())

    def test_read_failure_blocks_list_and_all_mutations(self):
        self.capture()
        original = self.path.read_bytes()
        for error in (PermissionError("secret"), FileNotFoundError("secret")):
            with patch("builtins.open", side_effect=error), patch.object(writes, "execute") as send:
                self.failure(self.capture, "Cannot read")
                for action in ("list", "edit", "drop", "create"):
                    args = Namespace(action=action, target=1, title="change")
                    self.failure(lambda: inbox.run_inbox(self.cfg, args), "Cannot read")
                send.assert_not_called()
            self.assertEqual(self.path.read_bytes(), original)
        self.assertNotIn("Inbox is empty", self.output.getvalue())

    def test_failed_save_keeps_original_and_removes_temporary_file(self):
        self.capture()
        original = self.path.read_bytes()

        def partial(store, fh, **kwargs):
            fh.write("partial")
            raise OSError("secret")

        for target, failure in (("tempfile.NamedTemporaryFile", PermissionError()),
                                ("json.dump", TypeError("secret")), ("json.dump", partial),
                                ("os.fsync", OSError()), ("os.replace", PermissionError())):
            with self.subTest(target=target), patch(target, side_effect=failure):
                self.failure(lambda: inbox._drop(self.cfg, self.args), "Could not save")
            self.assertEqual(self.path.read_bytes(), original)
            self.assertEqual(list(self.root.iterdir()), [self.path])
        self.assertNotIn("Dropped", self.output.getvalue())

    def test_windows_sharing_retries_only_the_prepared_rename(self):
        from core import state
        original = os.replace
        busy = PermissionError()
        busy.winerror = 32
        attempts = []

        def transient(src, dest):
            attempts.append((src, dest))
            if len(attempts) % 2:
                raise busy
            original(src, dest)

        with patch("os.replace", side_effect=transient), patch("core.resources.time.sleep"):
            self.capture()
            state.save_state(str(self.root / "memory.json"), {"saved": True})
        self.assertEqual(len(attempts), 4)
        self.assertEqual(attempts[0], attempts[1])
        self.assertEqual(attempts[2], attempts[3])
        self.assertEqual(inbox._load(self.cfg)["next"], 2)
        before = self.path.read_bytes()
        with patch("os.replace", side_effect=busy) as replace, patch("core.resources.time.sleep"):
            self.failure(lambda: inbox._drop(self.cfg, self.args), "Could not save")
        self.assertEqual(replace.call_count, 5)
        self.assertEqual(before, self.path.read_bytes())

    def test_temporary_handle_closed_before_same_directory_replace(self):
        replace = os.replace
        handles = []
        dump = json.dump

        def track(store, fh, **kwargs):
            handles.append(fh)
            return dump(store, fh, **kwargs)

        def check(src, dest):
            self.assertTrue(handles[-1].closed)
            self.assertEqual(Path(src).parent, Path(dest).parent)
            replace(src, dest)

        with patch("json.dump", side_effect=track), patch("os.replace", side_effect=check):
            self.capture()
            self.capture()
        self.assertEqual(len(handles), 2)
        self.assertEqual(inbox._load(self.cfg)["next"], 3)

    def file(self):
        with patch.object(inbox, "_suggest", return_value={}):
            inbox._create(self.cfg, self.args)

    def test_success_logs_and_retires_note(self):
        self.capture()
        with patch.object(writes, "execute", return_value={"key": "TEST-7"}) as send:
            self.file()
            self.failure(self.file, "No inbox note")
            send.assert_called_once()
        note = inbox._load(self.cfg)["notes"][0]
        self.assertTrue(note["dropped"])
        self.assertEqual(note["created"], "TEST-7")
        log = (self.root / "write-log.jsonl").read_text(encoding="utf-8")
        self.assertEqual(json.loads(log)["created"], "TEST-7")
        self.assertFalse(list(self.root.glob("*.pending")))

    def test_local_failures_after_creation_block_retry_until_reconciled(self):
        for target, reason in (("os.replace", "save inbox"), ("core.writes.log_write", "write log")):
            with self.subTest(target=target):
                self.capture()
                original = self.path.read_bytes()
                with patch.object(writes, "execute", return_value={"key": "TEST-7"}) as send:
                    with patch(target, side_effect=OSError("secret")):
                        self.failure(self.file, f"Jira created TEST-7.*{reason}.*pm inbox drop 1")
                    self.assertEqual(self.path.read_bytes(), original)
                    self.failure(self.file, "pending")
                    inbox._drop(self.cfg, self.args)
                    send.assert_called_once()
                self.assertTrue(inbox._load(self.cfg)["notes"][0]["dropped"])
                self.assertFalse(list(self.root.glob("*.pending")))
                self.path.unlink()

    def test_ambiguous_response_blocks_duplicate(self):
        self.capture()
        with patch.object(writes, "execute", side_effect=requests.Timeout("secret")) as send:
            self.failure(self.file, "Could not confirm")
            self.failure(self.file, "pending")
            send.assert_called_once()
        self.assertNotIn("secret", (self.root / "write-log.jsonl").read_text(encoding="utf-8"))

    def test_sent_json_null_keeps_note_and_blocks_retry(self):
        self.capture()
        original = self.path.read_bytes()
        self.cfg["jira"].update(base_url="https://example.invalid", email="", api_token="")
        response = requests.Response()
        response.status_code = 201
        response._content = b"null"
        with patch("core.sources.send", return_value=response) as send:
            self.failure(self.file, "Creation is uncertain")
            self.assertTrue((self.root / "inbox-1.pending").is_file())
            self.failure(self.file, "pending")
            send.assert_called_once()
        self.assertEqual(self.path.read_bytes(), original)

    def test_no_key_keeps_note_and_blocks_retry(self):
        self.capture()
        original = self.path.read_bytes()
        with patch.object(writes, "execute", return_value={}) as send:
            self.failure(self.file, "no issue key")
            self.failure(self.file, "pending")
            send.assert_called_once()
        self.assertEqual(self.path.read_bytes(), original)

    def test_failed_reservation_prevents_send(self):
        self.capture()
        original = self.path.read_bytes()
        real_open = open

        def deny_marker(path, mode="r", **kwargs):
            if mode == "x":
                raise PermissionError("secret")
            return real_open(path, mode, **kwargs)

        with patch("builtins.open", side_effect=deny_marker), patch.object(writes, "execute") as send:
            self.failure(self.file, "Cannot reserve")
            send.assert_not_called()
        self.assertEqual(self.path.read_bytes(), original)

    def test_capture_during_external_write_survives(self):
        self.capture()

        def create(cfg, action):
            self.capture()
            return {"key": "TEST-8"}

        with patch.object(writes, "execute", side_effect=create):
            self.failure(self.file, "Jira created TEST-8.*inbox changed")
        self.assertEqual([n["n"] for n in inbox._load(self.cfg)["notes"]], [1, 2])

    def test_dry_run_and_decline_leave_no_marker(self):
        self.capture()
        original = self.path.read_bytes()
        with patch.object(writes, "execute") as send:
            self.args.dry_run = True
            self.file()
            self.args.dry_run = self.args.yes = False
            with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", return_value="n"):
                self.file()
            send.assert_not_called()
        self.assertIn("Would POST", self.output.getvalue())
        self.assertEqual(list(self.root.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), original)
