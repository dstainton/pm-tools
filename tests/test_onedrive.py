"""Synthetic provider observations. Never use a live account or a user's profile."""
import contextlib
import io
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from commands import knowledge as cli, knowledge_status
from core import file_sources as files, knowledge, knowledge_sources, live
from core import onedrive as cloud, windows_files as win
from core.diagnostics import InputError
from tests import test_file_sources


@unittest.skipUnless(os.name == "nt", "Native Windows directory enumeration")
class NativeMetadata(unittest.TestCase):
    def test_enumerate_temporary_files_and_close_the_search(self):
        with tempfile.TemporaryDirectory() as home:
            folder = Path(home)
            (folder / "example.txt").touch()
            (folder / "nested").mkdir()
            flags = {name: value for name, value, tag in win.entries(folder)}
            self.assertEqual(set(flags), {"example.txt", "nested"})
            self.assertTrue(flags["nested"] & 0x10)
            self.assertFalse(flags["example.txt"] & 0x10)


class WindowsChecks(unittest.TestCase):
    def setUp(self):
        self.lib = lib = test_file_sources.Library()
        lib.setUp()
        self.addCleanup(lib.doCleanups)
        self.root = lib.folder.resolve()
        lib.cfg["file_roots"][0]["path"] = str(self.root)
        self.trial = self.root / "pm-residency-test"
        self.local = self.trial / cloud.LOCAL
        self.info = SimpleNamespace(pin=1, synced=1, root_id=17, size=380, error=0)
        self.entries = {self.root: (0x431, 0x9000701A), self.trial: (0x31, 0),
                        self.local: (0x80020, 0), self.trial / cloud.ONLINE: (0x500020, 0)}
        self.calls = []
        self.closed = []
        for p in (patch.object(cloud, "_accounts", return_value=[self.root]),
                  patch.object(cloud, "_root_id", return_value=17),
                  patch.object(cloud, "_cloud", side_effect=self.api),
                  patch.object(win, "_function", side_effect=self.function),
                  patch.object(win.ctypes, "get_last_error", return_value=18, create=True),
                  patch.object(win, "entry", side_effect=lambda p: self.entries.get(p, (0x31, 0)))):
            p.start()
            self.addCleanup(p.stop)

    def api(self, name, *args):
        self.calls.append(name)
        if name == "CfGetPlaceholderStateFromAttributeTag":
            return lambda flags, tag: 11 if flags == 0x431 else 9
        if name == "CfGetPlaceholderInfo":
            def info(handle, kind, data, length, size):
                self.assertEqual((handle, kind), (7, 0))
                self.assertGreaterEqual(length, 4124)
                item = data._obj
                item.pin, item.synced = self.info.pin, self.info.synced
                item.root_id, item.identity_size = self.info.root_id, 352
                size._obj.value = self.info.size
                return self.info.error
            return info
        if name == "CfGetPlaceholderRangeInfo":
            def ranges(handle, kind, offset, length, span, capacity, size):
                self.assertEqual((handle, kind, offset, length), (7, 1, 0, 35))
                span[0], span[1] = 0, length
                size._obj.value = capacity
                return 0
            return ranges
        self.fail(name)

    def function(self, name, *args):
        if name == "GetDriveTypeW":
            return lambda anchor: 3
        if name == "FindClose":
            return self.closed.append
        if name in ("FindFirstFileW", "FindNextFileW"):
            def listing(target, ptr):
                if name == "FindFirstFileW":
                    directory = next(p for p in (self.root, self.trial) if str(p / "*") == target)
                    self.listing = iter(directory.iterdir())
                path = next(self.listing, None)
                if path is None:
                    return 0
                ptr._obj.cFileName = path.name
                ptr._obj.dwFileAttributes, ptr._obj.dwReserved0 = self.entries[path]
                return 8 if name == "FindFirstFileW" else 1
            return listing
        self.assertEqual(name, "GetFileInformationByHandleEx")

        def handle_info(handle, kind, ptr, length):
            self.assertEqual((handle, kind), (7, 9))
            ptr._obj[0], ptr._obj[1] = self.entries[self.local]
            return True
        return handle_info

    def session(self):
        stack = contextlib.ExitStack()
        stack.enter_context(patch.object(cloud, "os", SimpleNamespace(name="nt")))
        stack.enter_context(cloud.validation(self.trial))
        return stack

    def test_laptop_flags_recheck_even_when_tags_are_hidden(self):
        with self.session():
            for meta in [(0x80020, 0), (0x80420, 0x9000701A)]:
                self.entries[self.local] = meta
                cloud.check_control(self.local)
                win.check_handle(7, self.local, files._WITHHOLD, 35)
                self.assertEqual(self.calls[-2:], ["CfGetPlaceholderInfo", "CfGetPlaceholderRangeInfo"])
            with self.assertRaises(PermissionError):
                cloud.check_boundary(self.trial / "unapproved.txt")
            with self.assertRaises(PermissionError):
                cloud.check_boundary(self.trial / cloud.ONLINE)
            self.entries[self.local] = (0x500020, 0)
            with self.assertRaises(PermissionError):
                cloud.check_control(self.local)
            with self.assertRaises(PermissionError):
                win.check_handle(7, self.local, files._WITHHOLD, 35)
        self.assertFalse(cloud.permitted(self.local))
        with self.assertRaises(PermissionError):
            cloud.check_boundary(self.local)

    def test_local_handle_must_prove_sync_pin_and_account(self):
        with self.session():
            for key, invalid in (("pin", 0), ("synced", 0), ("root_id", 99), ("size", 379),
                                 ("size", 4129), ("error", 5)):
                with self.subTest(key=key), patch.object(self.info, key, invalid), self.assertRaises(PermissionError):
                    win.check_handle(7, self.local, files._WITHHOLD, 35)
            self.assertNotIn("CfGetPlaceholderRangeInfo", self.calls)
            with patch.object(cloud, "_accounts", return_value=[]), self.assertRaises(PermissionError):
                win.check_handle(7, self.local, files._WITHHOLD, 35)

    def test_reject_nested_account_unknown_tag_unsafe_parent_and_changed_registration(self):
        self.trial.mkdir()
        self.assertTrue(cloud.inspect_folder(self.trial, self.root))
        with patch.object(cloud, "_accounts", return_value=[self.root, self.trial]), self.assertRaises(PermissionError):
            cloud.inspect_folder(self.trial, self.root)
        with patch.object(cloud, "_root_id", side_effect=[17, 19]), self.assertRaises(PermissionError):
            cloud.inspect_folder(self.trial, self.root)
        for flags, tag in [(0x31, 0), (0x431, 0), (0x431, 0xa0000003), (0x50431, 0x9000701a)]:
            self.entries[self.root] = flags, tag
            with self.subTest(flags=flags, tag=tag), self.assertRaises(PermissionError):
                cloud.inspect_folder(self.trial, self.root)

    def test_explicit_diagnosis_only_counts_metadata_and_avoids_links(self):
        self.trial.mkdir()
        self.local.touch()
        (self.trial / cloud.ONLINE).touch()
        for name, flags, tag in [("link", 0x431, 0xa0000003), ("remote", 0x500031, 0),
                                 ("Private", 0x31, 0)]:
            path = self.root / name
            path.mkdir()
            (path / "confidential").touch()
            self.entries[path] = flags, tag
        root = self.lib.cfg["file_roots"][0]
        root.update(onedrive_root=cloud.inspect_folder(self.root, self.root), collection="onedrive-metadata")
        with patch.object(files, "Feed", side_effect=AssertionError), patch.object(win, "open_local", side_effect=AssertionError):
            report = files.diagnose(self.lib.cfg, "files:Plans")
        self.assertEqual(report["status"], "checked", report)
        self.assertEqual(self.closed, [8, 8])
        self.assertEqual(report["counts"], dict(directories_checked=2, online_only=1, pinned=1,
                                                uncertain=0, skipped_directories=3, intentional=1,
                                                descendants_unknown=True))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli._print({"diagnostic": report})
        self.assertIn("Online-only files skipped | 1", out.getvalue())
        for secret in [cloud.LOCAL, cloud.ONLINE, str(self.root), "confidential", root["onedrive_root"]]:
            self.assertNotIn(secret, out.getvalue() + str(report))
        with patch.object(cloud, "_root_id", return_value=123), patch("os.scandir", side_effect=AssertionError):
            self.assertEqual(files.diagnose(self.lib.cfg, "files:Plans")["status"], "unavailable")

    def test_large_metadata_check_counts_all_entries_without_individual_file_lookups(self):
        root = self.lib.cfg["file_roots"][0]
        root.update(onedrive_root=cloud.inspect_folder(self.root, self.root), collection="onedrive-metadata")
        progress = []
        entries = ((f"control-{n}.txt", 0x500020, 0) for n in range(10001))
        with patch.object(win, "entries", return_value=entries), patch.object(files, "_opened", side_effect=AssertionError):
            result = files.diagnose(self.lib.cfg, "files:Plans", progress.append)
        self.assertEqual(result["counts"]["online_only"], 10001)
        self.assertEqual(progress[-1], "10,000 entries checked")
        self.assertFalse(any(call.args[0].suffix == ".txt" for call in win.entry.call_args_list))

    def test_interrupted_enumeration_closes_handle_and_discards_partial_counts(self):
        self.trial.mkdir()
        root = self.lib.cfg["file_roots"][0]
        root.update(onedrive_root=cloud.inspect_folder(self.root, self.root), collection="onedrive-metadata")
        with patch.object(win.ctypes, "get_last_error", return_value=5), \
                patch.object(win.ctypes, "WinError", return_value=PermissionError(), create=True):
            report = files.diagnose(self.lib.cfg, "files:Plans")
        self.assertEqual(report["status"], "unavailable")
        self.assertNotIn("counts", report)
        self.assertEqual(self.closed, [8])

    def test_registry_alone_never_grants_routine_access(self):
        self.entries[self.root] = (0x31, 0)
        with patch.object(files, "_read", side_effect=AssertionError), self.assertRaises(PermissionError):
            files.Feed(self.lib.cfg, "files:Plans", print, None)

    def test_withdrawal_requires_windows_denial_and_never_requests_text(self):
        from scripts import check_onedrive
        denied = PermissionError()
        denied.winerror = 5
        with patch.object(files, "validate"), patch("builtins.input", return_value="CHECK"), \
                contextlib.redirect_stdout(io.StringIO()):
            with patch.object(files, "_opened", side_effect=denied):
                self.assertIn("Windows denied", check_onedrive._withdrawal(self.lib.cfg, self.trial, {"stamp": []}))
            for exc in (PermissionError(), FileNotFoundError()):
                with patch.object(files, "_opened", side_effect=exc), self.assertRaises(OSError):
                    check_onedrive._withdrawal(self.lib.cfg, self.trial, {"stamp": []})
            with patch.object(files, "_opened") as opened, self.assertRaises(PermissionError):
                check_onedrive._withdrawal(self.lib.cfg, self.trial, {"stamp": []})
            opened.return_value.__enter__.return_value.read.assert_not_called()

    def test_invalid_or_contradictory_flags_never_qualify(self):
        for flags, tag in [(0x500420, 0), (0x500020, 0x9000701A), (0x100020, 0),
                           (0x580020, 0), (0x80420, 0xA0000003), (0x80030, 0)]:
            self.assertFalse(cloud.online_only(flags, tag))
            self.assertFalse(cloud.pinned_candidate(flags, tag))

    @unittest.skipIf(os.name == "nt", "Uses POSIX file descriptors with the simulated provider")
    def test_trial_script_checks_both_availability_states(self):
        from scripts import check_onedrive
        self.trial.mkdir()
        self.local.write_text("Orchid")
        (self.trial / cloud.ONLINE).write_text("Juniper")
        with patch.object(cloud, "os", SimpleNamespace(name="nt")), contextlib.redirect_stdout(io.StringIO()):
            self.assertIn("verified", check_onedrive.trial(self.trial))
            self.entries[self.local] = (0x500020, 0)
            with patch.object(files, "_read", side_effect=AssertionError):
                self.assertIn("Both online-only", check_onedrive.trial(self.trial))


class Withholding(unittest.TestCase):
    def setUp(self):
        self.lib = lib = test_file_sources.Library()
        lib.setUp()
        self.addCleanup(lib.doCleanups)
        self.root = lib.cfg["file_roots"][0]
        self.root.update(collection="managed")
        self.path = lib.folder / "plan.txt"
        self.path.write_text("Orchid")
        self.assertEqual(lib.sync()["indexed"], 1)
        self.ref = lib.find("Orchid")[0]["reference"]

    def test_old_index_hidden_and_live_scheduled_and_direct_reads_excluded(self):
        lib = self.lib
        self.root.update(onedrive_root="binding", collection="onedrive-metadata")
        self.assertNotIn("files:Plans", knowledge_sources.configured(lib.cfg))
        with patch.object(files, "_read", side_effect=AssertionError):
            self.assertFalse(lib.find("Orchid"))
            self.assertFalse(lib.find(reference=self.ref))
            self.assertFalse(files.verify(lib.cfg, "files:Plans", self.path.name, {}))
            for scheduled in (False, True):
                with self.assertRaises(InputError):
                    knowledge.sync(lib.db, lib.cfg, "files:Plans", restart=True, scheduled=scheduled)
            with self.assertRaises(InputError):
                live.read(lib.db, lib.cfg, "document", self.path.name, root="files:Plans")
            with self.assertRaises(files.FileProblem):
                files.validate(lib.cfg, self.root)

    def test_registration_withdraws_previously_ordinary_source_even_during_rescan(self):
        lib = self.lib
        self.assertEqual(lib.sync(pages=1)["status"], "partial")
        with patch.object(cloud, "_accounts", return_value=[lib.folder]), patch.object(files, "_read", side_effect=AssertionError):
            self.assertFalse(lib.find(reference=self.ref))
            self.assertFalse(lib.find("Orchid"))

    def test_scheduled_refresh_still_checks_the_separate_ordinary_folder(self):
        lib = self.lib
        preview = lib.folder.parent / "restricted"
        preview.mkdir()
        (preview / "secret.txt").write_text("Juniper")
        lib.cfg["file_roots"].append(dict(self.root, name="Restricted", path=str(preview),
                                          collection="onedrive-metadata", onedrive_root="test"))
        selected = knowledge_sources.configured(lib.cfg)
        self.assertEqual(selected, ["files:Plans"])
        with patch.object(files, "_metadata_counts", side_effect=AssertionError), \
                patch.object(cloud, "_accounts", return_value=[preview]):
            state = knowledge.refresh(lib.db, lib.cfg, selected, 20, False, True, lambda msg: None)
        self.assertEqual(state["files:Plans"]["status"], "complete")
        self.assertFalse(lib.find("Juniper"))
        self.assertEqual(len(lib.find("Orchid")), 1)

    def test_denied_recheck_withholds_text_and_reference(self):
        with patch.object(files, "_opened", side_effect=PermissionError):
            self.assertFalse(self.lib.find(reference=self.ref))
            self.assertFalse(self.lib.find("Orchid"))

    def test_online_only_counts_removal_and_no_content_or_old_reference(self):
        lib = self.lib
        entry = SimpleNamespace(path=str(self.path), name=self.path.name, stat=lambda **kw:
                                SimpleNamespace(st_mode=self.path.stat().st_mode, st_file_attributes=0x500020))
        with patch("os.scandir") as scan, patch.object(files, "_read", side_effect=AssertionError):
            scan.return_value.__enter__.return_value = [entry]
            state = lib.sync()
        self.assertEqual(state["files"]["online_only"], 1)
        self.assertEqual(state["indexed"], 0)
        self.assertIn("Online-only files skipped | 1", list(knowledge_status._folder_counts(state, False)))
        self.assertFalse(lib.find(reference=self.ref))
