"""Exercise real isolated parsers with synthetic media-heavy documents at the input limits."""
import io
from pathlib import Path
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import file_sources as files, knowledge


def _pdf(path, size):
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 10 80 Td (Orchid) Tj ET")
    page[NameObject("/Contents")] = content
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject(
        {NameObject("/F1"): font})})
    stream = io.BytesIO()
    writer.write(stream)
    before, marker, location = stream.getvalue().rpartition(b"startxref")
    offset = int(location.split()[0])
    trailer = before[offset:] + marker
    end = b"\n0000000000\n%%EOF\n"
    new_offset = size - len(trailer) - len(end)
    with path.open("wb") as output:
        output.write(before[:offset])
        # Null is PDF whitespace. Keep offsets for every existing object unchanged.
        output.seek(new_offset - 1)
        output.write(b"\n" + trailer + f"\n{new_offset:010d}\n%%EOF\n".encode())


def document(path, size):
    fmt = path.suffix[1:]
    if fmt == "pdf":
        return _pdf(path, size)
    members = {
        "pptx": {
            "ppt/presentation.xml": '<p xmlns="s" xmlns:r="r"><sldIdLst><sldId r:id="r1"/></sldIdLst></p>',
            "ppt/_rels/presentation.xml.rels": '<R><r Id="r1" Type="slide" Target="slides/s.xml"/></R>',
            "ppt/slides/s.xml": '<s xmlns="s"><p><t>Orchid</t></p></s>'},
        "docx": {"word/document.xml": '<doc xmlns="w"><body><p><r><t>Orchid</t></r></p></body></doc>'},
        "xlsx": {
            "xl/workbook.xml": '<w xmlns="s" xmlns:r="r"><sheets><sheet name="A" r:id="s"/></sheets></w>',
            "xl/_rels/workbook.xml.rels": '<R><r Id="s" Type="worksheet" Target="sheet.xml"/></R>',
            "xl/sheet.xml": '<w xmlns="s"><sheetData><row><c r="A1" t="inlineStr"><is><t>Orchid</t></is></c>'
                            '</row></sheetData></w>'},
    }[fmt]
    name = next(iter(members)).split("/")[0] + "/media/photo.jpg"
    members[name] = b""
    sample = io.BytesIO()
    with zipfile.ZipFile(sample, "w") as archive:
        for key, value in members.items():
            archive.writestr(key, value)
    with zipfile.ZipFile(path, "w") as archive:
        for key, value in members.items():
            if key != name:
                archive.writestr(key, value)
        with archive.open(name, "w") as media:
            left = size - sample.tell()
            block = bytes(files.MIB)
            while left:
                part = block[:left]
                media.write(part)
                left -= len(part)


def measure(fmt, mb):
    with tempfile.TemporaryDirectory() as home:
        folder = Path(home, "trial")
        folder.mkdir()
        path = folder / ("sample." + fmt)
        document(path, mb * files.MIB)
        root = dict(name="Demo", path=str(folder), formats=[fmt], exclude=[],
                    collection="managed", max_files="auto", max_mb="auto")
        cfg = dict(state=dict(local_path=str(Path(home, "private"))), file_roots=[root])
        with knowledge.connect(cfg) as db:
            start = time.perf_counter()
            result = knowledge.sync(db, cfg, "files:Demo")
            if (result["status"] != "complete" or result["indexed"] != 1
                    or not knowledge.retrieve(db, cfg, "Orchid", source="files")["results"]
                    or path.stat().st_size != mb * files.MIB):
                raise RuntimeError("Size, indexing or verified read failed")
            print(f"{fmt} {mb} MiB verified in {time.perf_counter() - start:.2f}s", flush=True)


if __name__ == "__main__":
    for kind in files.FORMAT_MB:
        measure(kind, files.format_limit(kind))
