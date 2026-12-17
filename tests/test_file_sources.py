import os
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from core import answers, file_sources as files, knowledge
from tests import test_knowledge


def package(path, entries):
    with zipfile.ZipFile(path, "w") as archive:
        for name, xml in entries.items():
            archive.writestr(name, xml)


def root(folder):
    return dict(name="Plans", path=str(folder), formats=list(files.FORMATS), exclude=["Private"],
                project="APP", product="P", workstream="W", max_files=100, max_mb=1)


class Library(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name, "library")
        self.folder.mkdir()
        self.cfg = dict(state=dict(local_path=str(self.folder.parent / "state")),
                        file_roots=[root(self.folder)], products=[dict(abbrev="P")],
                        workstreams=[dict(abbrev="W", product="P")])
        context = knowledge.connect(self.cfg)
        self.db = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)

    def sync(self, **kw):
        result = knowledge.sync(self.db, self.cfg, "files:Plans", **kw)
        if self.folder.is_dir() and result["status"] == "unavailable":
            self.fail(result)
        return result

    def find(self, query=None, **kw):
        return knowledge.retrieve(self.db, self.cfg, query, **kw)["results"]

    def test_windows_availability_and_reparse_metadata(self):
        local, pinned, unpinned = 0x20, 0x80000, 0x100000
        reparse, offline, on_open, on_read = 0x400, 0x1000, 0x40000, 0x400000
        for attributes, tag, mode, withheld in [
                (0x80, 0, stat.S_IFREG, False), (local, 0, stat.S_IFREG, False),
                (local | pinned, 0, stat.S_IFREG, False), (unpinned, 0, stat.S_IFREG, True),
                (pinned | on_read, 0, stat.S_IFREG, True), (offline, 0, stat.S_IFREG, True),
                (on_open, 0, stat.S_IFDIR, True), (on_read, 0, stat.S_IFREG, True),
                (pinned | reparse, 0x9000001A, stat.S_IFREG, True),  # Cloud placeholder
                (reparse, 0xA0000003, stat.S_IFDIR, True),  # Junction
                (reparse, 0xA000000C, stat.S_IFLNK, True),
                (reparse, 0, stat.S_IFREG, True), (local, 1, stat.S_IFREG, True)]:
            with self.subTest(attributes=attributes, tag=tag):
                info = SimpleNamespace(st_mode=mode, st_file_attributes=attributes, st_reparse_tag=tag)
                self.assertEqual(files._unsafe(info), withheld)

    def test_enumeration_recall_flag_prevents_open(self):
        entry = MagicMock(path=str(self.folder / "virtual.txt"))
        entry.stat.return_value = SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0x40000)
        with patch("core.file_sources.os.scandir") as scan, patch("core.file_sources._read") as read:
            scan.return_value.__enter__.return_value = [entry]
            result = self.sync()
            self.assertEqual(result["status"], "complete")
            self.assertEqual(result["indexed"], 0)
            self.assertIn("1 skipped", str(result["limitations"]))
            entry.stat.assert_called_with(follow_symlinks=False)
            read.assert_not_called()

    def test_structures_and_cross_source_question(self):
        package(self.folder / "policy.docx", {
            "word/document.xml": '<doc xmlns="w"><body><p><pPr><pStyle val="Heading1"/></pPr>'
                                 '<r><t>Orchid pilot</t></r></p><tbl><tr><tc><p><t>Orchid consent</t></p>'
                                 '</tc></tr></tbl></body></doc>',
            "docProps/core.xml": '<props><creator>Board</creator><revision>3</revision></props>'})
        package(self.folder / "plan.pptx", {
            "ppt/presentation.xml": '<p xmlns="s" xmlns:r="r"><sldIdLst><sldId r:id="r1"/></sldIdLst></p>',
            "ppt/_rels/presentation.xml.rels": '<R><r Id="r1" Type="slide" Target="slides/s.xml"/></R>',
            "ppt/slides/s.xml": '<s xmlns="s"><p><t>Launch</t></p></s>',
            "ppt/slides/_rels/s.xml.rels": '<R><r Id="n" Type="notesSlide" Target="../notes.xml"/></R>',
            "ppt/notes.xml": '<s xmlns="s"><p><t>Orchid needs permission</t></p></s>'})
        package(self.folder / "lots.xlsx", {
            "xl/workbook.xml": '<w xmlns="s" xmlns:r="r"><sheets><sheet name="Lots" r:id="s"/></sheets></w>',
            "xl/_rels/workbook.xml.rels": '<R><r Id="s" Type="worksheet" Target="sheet.xml"/></R>',
            "xl/sheet.xml": '<w xmlns="s"><sheetData><row><c r="A1" t="inlineStr"><is><t>Orchid 001</t></is></c>'
                            '<c r="B1"><f>1+2</f><v>3</v></c></row></sheetData></w>'})
        for i in range(6):
            (self.folder / f"plan-{i}.txt").write_text("Orchid notes")
        fixture = test_knowledge.EvidenceTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.cfg.update(file_roots=self.cfg["file_roots"])
        for source in ("jira", "confluence", "files:Plans"):
            result = fixture.sync(source)
            self.assertEqual(result["status"], "complete", result)
        for mode in ("lexical", "hybrid"):
            with patch("core.knowledge_vectors.encode", side_effect=lambda cfg, rows: [[1., 0.]] * len(rows)):
                result = answers.ask(fixture.db, fixture.cfg, "What was approved for Orchid?",
                                     limit=24, retrieval=mode)
            self.assertEqual(sum(c["kind"] == "file" for c in result["citations"]), 9)
            self.assertEqual(result["retrieval"], mode)
            self.assertEqual({c["source"] for c in result["citations"]}, {"jira", "confluence", "files:Plans"})
            self.assertNotEqual(result["outcome"], "answer")
            cites = {c["title"]: c for c in result["citations"]}
            self.assertIn("B1=formula =1+2 (unverified cache 3)", cites["lots.xlsx"]["quote"])
            self.assertIn("001", cites["lots.xlsx"]["quote"])
            self.assertEqual(cites["plan.pptx"]["location"], "slide 1 notes")
            row = fixture.hits(None, reference=cites["policy.docx"]["reference"])[0]
            self.assertIn("table 1 row 1", row["passage"])
            self.assertEqual(row["metadata"]["document"]["creator"], "Board")

    def test_pdf_markdown_and_plain_text_locators(self):
        from pypdf import PdfWriter
        from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
        writer = PdfWriter()
        writer.add_blank_page(width=300, height=300)
        page = writer.add_blank_page(width=300, height=300)
        content = DecodedStreamObject()
        content.set_data(b"BT /F1 12 Tf 10 80 Td (Orchid paused) Tj ET")
        page[NameObject("/Contents")] = content
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
        with (self.folder / "board.pdf").open("wb") as output:
            writer.write(output)
        (self.folder / "plan.md").write_text("# Orchid\n[Background](board.pdf)")
        (self.folder / "record.txt").write_text("Change\nOrchid approval pending")
        self.assertEqual(self.sync()["indexed"], 3)
        passages = {row["title"]: self.find(reference=row["reference"])[0]["passage"]
                    for row in self.find("Orchid")}
        self.assertIn("page 2 | Orchid paused", passages["board.pdf"])
        self.assertIn("line 2 | Orchid approval pending", passages["record.txt"])
        self.assertIn("[Background](board.pdf)", passages["plan.md"])

    def test_file_cautions_keep_independent_decisions_but_cannot_prove_them(self):
        from tests.knowledge_cases import corpus
        with corpus() as f:
            f.cfg.update(file_roots=self.cfg["file_roots"])
            (self.folder / "bad.pdf").write_text("invalid")
            for add_file in (False, True):
                if add_file:
                    (self.folder / "notice.txt").write_text("Juniper automatic routing was approved.")
                self.assertEqual(f.sync("files:Plans")["status"], "complete")
                result = answers.ask(f.db, f.cfg, "What was approved for Juniper?")
                self.assertEqual(result["outcome"], "partial")
                self.assertIn("cannot replace", str(result["conclusions"]))
                self.assertIn("files were skipped", str(result["gaps"]))
                self.assertIn("Jira and Confluence", str(result["warnings"]))
                self.assertFalse(answers.ask(f.db, f.cfg, "Juniper", source="files")["conclusions"])
                self.assertFalse(answers.ask(f.db, f.cfg, "Dune")["conclusions"])

    def test_file_measurement_cannot_establish_or_replace_a_jira_observation(self):
        fixture = test_knowledge.EvidenceTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        fixture.cfg.update(file_roots=self.cfg["file_roots"])
        fixture.pages["56"] = test_knowledge.page("56", "<p>Elm reliability target is at least 95%.</p>")
        fixture.issues = [test_knowledge.issue(title="Elm observed reliability 91%")]
        (self.folder / "update.txt").write_text("Elm observed reliability 99%")
        for source in ("jira", "confluence", "files:Plans"):
            self.assertEqual(fixture.sync(source)["status"], "complete")
        question = "Did Elm meet its reliability target?"
        result = answers.ask(fixture.db, fixture.cfg, question)
        self.assertEqual(result["outcome"], "partial")
        self.assertIn("4 percentage points below", str(result["conclusions"]))
        fixture.issues = [test_knowledge.issue(title="Elm reliability pending")]
        fixture.sync("jira", restart=True)
        self.assertFalse(answers.ask(fixture.db, fixture.cfg, question)["conclusions"])

    def test_incremental_revisions_duplicates_and_access(self):
        left = self.folder / "one.csv"
        right = self.folder / "two.csv"
        for path in (left, right):
            path.write_text("Name,Id\nOrchid,0002")
        self.assertEqual(self.sync()["indexed"], 2)
        rows = self.find("Orchid", product="P", source="files")
        self.assertFalse(self.find("Orchid", product="Q"))
        self.assertEqual(len({r["reference"] for r in rows}), 2)
        with patch("core.file_sources.subprocess.run") as parser:
            self.assertEqual(self.sync()["unchanged"], 2)
            parser.assert_not_called()
        left.write_text("Name,Id\nOrchid,0099")
        self.assertEqual(self.sync()["removed"], 0)
        first = next(r for r in rows if r["title"] == left.name)
        self.assertFalse(self.find(reference=first["reference"]))
        right.rename(self.folder / "three.csv")
        self.assertEqual(self.sync()["removed"], 1)
        with patch("core.file_sources._read", side_effect=PermissionError):
            self.assertFalse(self.find("Orchid"))
            self.assertEqual(self.sync()["status"], "restricted")
        self.folder.rename(self.folder.parent / "disconnected")
        self.assertEqual(self.sync()["status"], "unavailable")
        self.assertFalse(self.find("Orchid"))
        self.assertEqual(knowledge.purge(self.db), 2)

    def scheduled(self, pages=1):
        source = "files:Plans"
        with knowledge.writer(self.cfg):
            return knowledge.refresh(self.db, self.cfg, [source], pages, False, True, lambda msg: None)[source]

    def test_scheduled_inventory_change(self):
        for i in range(11):
            (self.folder / f"{i}.txt").write_text("Orchid")
        self.assertEqual(self.scheduled()["status"], "partial")
        (self.folder / "0.txt").write_text("Changed policy")
        recovered = self.scheduled()
        self.assertFalse(self.find("Orchid"))
        finished = self.scheduled()
        self.assertEqual((recovered["status"], finished["status"]), ("partial", "complete"))
        self.assertEqual(len(self.find("Changed")), 1)
        self.assertEqual(len(self.find("Orchid", limit=20)), 10)

    def test_recovery_budget_survives_interruption_and_stops_on_churn(self):
        for i in range(11):
            (self.folder / f"{i}.txt").write_text("Original")
        self.scheduled()
        path = self.folder / "0.txt"
        path.write_text("New text")
        with patch.object(files.Feed, "page", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.scheduled()
        self.assertEqual(knowledge.last_refresh(self.db)["result"], "interrupted")
        self.assertFalse(self.find("Original"))
        self.assertEqual(self.scheduled()["status"], "partial")
        path.write_text("Still changing")
        failed = self.scheduled()
        self.assertEqual(failed["status"], "unavailable")
        self.assertIn("--restart", failed["reason"])
        with patch.object(files.Feed, "inventory") as inventory:
            skipped = self.scheduled()
            self.assertEqual(skipped["activity"], "skipped")
            self.assertEqual(skipped, dict(failed, activity="skipped", detail=skipped["detail"]))
            inventory.assert_not_called()
        self.assertFalse(self.find("Original"))
        self.assertEqual(self.sync(restart=True)["status"], "complete")
        self.assertEqual(len(self.find("changing")), 1)

    def test_scheduled_expiry_limits_and_access_failures(self):
        for i in range(11):
            (self.folder / f"{i}.txt").write_text("Original")
        prior = self.scheduled()
        with patch.object(knowledge, "MAX_AGE", -1), patch.object(files.Feed, "inventory") as inventory:
            self.assertEqual(self.scheduled()["status"], "stale")
            self.assertFalse(self.find("Original"))
            inventory.assert_not_called()
        with patch.object(files.Feed, "inventory", side_effect=FileNotFoundError):
            failed = self.scheduled()
            self.assertEqual(failed["started"], prior["started"])
            self.assertIn("connection", failed["reason"])
        with patch.object(files.Feed, "inventory", side_effect=PermissionError):
            self.assertEqual(self.scheduled()["status"], "restricted")
        self.assertFalse(self.find("Original"))
        self.cfg["file_roots"][0]["max_files"] = 2
        capped = self.scheduled()
        self.assertIn("File limit", capped["reason"])
        with patch.object(files.Feed, "inventory") as inventory:
            skipped = self.scheduled()
            self.assertEqual(skipped["activity"], "skipped")
            self.assertEqual(skipped, dict(capped, activity="skipped", detail=skipped["detail"]))
            inventory.assert_not_called()

    def test_bounded_continuation_omissions_and_recovery(self):
        for i in range(11):
            (self.folder / f"{i}.txt").write_text("Orchid")
        (self.folder / "bad.pdf").write_text("broken")
        (self.folder / "other.doc").write_text("legacy")
        (self.folder / "Private").mkdir()
        (self.folder / "Private" / "personal.md").write_text("private")
        (self.folder / "index.html").write_text('<p>Orchid</p><script>phonehome</script><a href="target">link</a>')
        self.assertEqual(self.sync(pages=1)["status"], "partial")
        self.assertFalse(self.find("Orchid"))
        result = self.sync()
        self.assertEqual(result["indexed"], 12)
        self.assertEqual(result["excluded"], 1)
        self.assertEqual(len(result["limitations"]), 2)
        self.assertFalse(self.find("phonehome"))
        self.assertFalse(self.find("private"))
        self.assertTrue(self.find("target"))

    @unittest.skipIf(os.name == "nt", "Creating Windows links can require local privileges")
    def test_outside_link_and_ancestor_rejected(self):
        secret = self.folder.parent / "other.txt"
        secret.write_text("private")
        (self.folder / "link.txt").symlink_to(secret)
        self.assertEqual(self.sync()["indexed"], 0)
        alias = self.folder.parent / "alias"
        alias.symlink_to(self.folder)
        self.cfg["file_roots"][0]["path"] = str(alias)
        self.assertEqual(self.sync()["status"], "restricted")
