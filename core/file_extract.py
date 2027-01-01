"""Isolated reader. Accept bounded bytes on stdin, never a document path or URL."""
import csv
import io
import json
import posixpath
import re
import sys
import zipfile
from html.parser import HTMLParser

from defusedxml import ElementTree as xml


class HTML(HTMLParser):
    def __init__(self, add):
        super().__init__()
        self.add = add
        self.hidden = 0
        self.heading = ""

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "template", "noscript"):
            self.hidden += 1
        if re.fullmatch("h[1-6]", tag):
            self.heading = tag
        if tag == "a" and not self.hidden:
            self.add(f"link line {self.getpos()[0]}", dict(attrs).get("href") or "")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "template", "noscript"):
            self.hidden = max(0, self.hidden - 1)
        if self.heading == tag:
            self.heading = ""

    def handle_data(self, data):
        if not self.hidden:
            self.add(f"{self.heading or 'text'} line {self.getpos()[0]}", data)


def _text(node):
    return "".join(t.text or "" for t in node.iterfind(".//{*}t"))


def _office(stream, fmt, add, managed):
    archive = zipfile.ZipFile(stream)
    members = archive.infolist()
    # Media is never decoded. Reject attempts to use it as an XML relationship.
    media = re.compile(r"^(?:ppt|word|xl)/media/[^/]+$", re.I)
    parts = [i for i in members if not managed or not media.fullmatch(i.filename)]
    if (len(members) > 3000 or len(set(archive.namelist())) != len(members)
            or sum(i.file_size for i in parts) > 48 * 1024 ** 2
            or any(i.file_size > 12 * 1024 ** 2 for i in parts)
            or any(i.flag_bits & 1 or i.filename.lower().endswith("vbaproject.bin")
                   or ".." in i.filename.split("/") or i.filename.startswith("/") or chr(92) in i.filename
                   for i in members)):
        raise ValueError
    remaining = 48 * 1024 ** 2

    def read(name):
        nonlocal remaining
        if media.fullmatch(name):
            raise ValueError
        remaining -= archive.getinfo(name).file_size
        if remaining < 0:
            raise ValueError
        return xml.fromstring(archive.read(name), forbid_dtd=True)

    def relations(name):
        path, base = posixpath.split(name)
        rels = f"{path}/_rels/{base}.rels"
        if rels not in archive.namelist():
            return {}
        return {r.attrib["Id"]: (r.attrib["Type"].split("/")[-1],
                                posixpath.normpath(posixpath.join(path, r.attrib["Target"])).lstrip("/"))
                for r in read(rels) if r.get("TargetMode", "Internal") == "Internal"}

    def linked(node, links, kind):
        key = next(v for k, v in node.attrib.items() if k.endswith("}id"))
        actual, name = links[key]
        if actual != kind or name.startswith("../"):
            raise ValueError
        return name

    metadata = {}
    if "docProps/core.xml" in archive.namelist():
        for field in read("docProps/core.xml"):
            key = field.tag.split("}")[-1]
            if key in ("creator", "revision", "modified", "created", "title", "lastModifiedBy"):
                metadata[key] = field.text

    if fmt == "docx":
        body = read("word/document.xml").find("{*}body")
        paragraph = table = 0
        for node in body:
            if node.tag.endswith("}p"):
                paragraph += 1
                style = node.find("{*}pPr/{*}pStyle")
                label = next(iter(style.attrib.values()), "") if style is not None else ""
                add(f"paragraph {paragraph} {label}".strip(), _text(node))
            elif node.tag.endswith("}tbl"):
                table += 1
                for i, row in enumerate(node.findall("{*}tr"), 1):
                    add(f"table {table} row {i}", " | ".join(_text(c) for c in row.findall("{*}tc")))
    elif fmt == "pptx":
        main = "ppt/presentation.xml"
        links = relations(main)
        for i, slide in enumerate(read(main).findall("{*}sldIdLst/{*}sldId"), 1):
            part = linked(slide, links, "slide")
            add(f"slide {i}", "\n".join(_text(p) for p in read(part).iterfind(".//{*}p")))
            for kind, target in relations(part).values():
                if kind == "notesSlide":
                    add(f"slide {i} notes", "\n".join(_text(p) for p in read(target).iterfind(".//{*}p")))
    else:
        main = "xl/workbook.xml"
        links = relations(main)
        shared = []
        if "xl/sharedStrings.xml" in archive.namelist():
            shared = [_text(si) for si in read("xl/sharedStrings.xml")]
        for sheet in read(main).findall("{*}sheets/{*}sheet"):
            title = sheet.attrib["name"]
            part = linked(sheet, links, "worksheet")
            for kind, target in relations(part).values():
                if kind == "table":
                    table = read(target)
                    add(f"{title}!{table.attrib['ref']}", "Table " + table.attrib["displayName"])
            for row in read(part).iterfind("{*}sheetData/{*}row"):
                cells = []
                for cell in row.findall("{*}c"):
                    ref = cell.attrib["r"]
                    value = cell.findtext("{*}v") or ""
                    typ = cell.get("t", "n")
                    if typ == "s":
                        value = shared[int(value)]
                    elif typ == "inlineStr":
                        value = _text(cell)
                    formula = cell.find("{*}f")
                    if formula is not None:
                        value = (f"formula ={formula.text or '[shared or missing]'} "
                                 f"(unverified cache {value or 'absent'})")
                    if value:
                        cells.append(f"{ref}={value}")
                if cells:
                    add(f"{title}!{cells[0].split('=')[0]}", " | ".join(cells))
    return metadata


def extract(fmt, data, *, managed=False):
    stream = io.BytesIO(data) if isinstance(data, bytes) else data
    blocks = []
    size = 0

    def add(where, text):
        nonlocal size
        size += len(where) + len(text)
        if size > 1000000 or len(blocks) >= 20000 or "\x00" in text:
            raise ValueError
        if text.strip():
            blocks.append((where, text))

    metadata = {}
    if fmt in ("docx", "pptx", "xlsx"):
        metadata = _office(stream, fmt, add, managed)
    elif fmt == "pdf":
        from pypdf import PdfReader
        pdf = PdfReader(stream)
        if pdf.is_encrypted or len(pdf.pages) > 400:
            raise ValueError
        if pdf.metadata:
            metadata.update(creator=pdf.metadata.author, title=pdf.metadata.title)
        for i, page in enumerate(pdf.pages, 1):
            add(f"page {i}", page.extract_text())
    else:
        text = stream.read().decode("utf-8-sig")
        if fmt in ("html", "htm"):
            reader = HTML(add)
            reader.feed(text)
            reader.close()
        elif fmt == "csv":
            rows = csv.reader(io.StringIO(text, newline=""), strict=True)
            header = next(rows)
            add("header", json.dumps(header, ensure_ascii=False))
            for i, row in enumerate(rows, 2):
                add(f"record {i}", " | ".join(f"{header[j] if j < len(header) else j+1}={v}"
                                             for j, v in enumerate(row)))
        else:
            for i, line in enumerate(text.splitlines(), 1):
                add(f"line {i}", line)
    if not blocks:
        raise ValueError
    return dict(blocks=blocks, document=metadata)


def _windows_limit():
    """Assign this short-lived worker to its own memory-limited Windows job."""
    import ctypes as c
    from ctypes import wintypes as w

    class Basic(c.Structure):
        _fields_ = [("times", c.c_int64 * 2), ("flags", w.DWORD),
                    ("working_set", c.c_size_t * 2), ("processes", w.DWORD),
                    ("affinity", c.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD)]

    class Extended(c.Structure):
        _fields_ = [("basic", Basic), ("io", c.c_uint64 * 6), ("memory", c.c_size_t),
                    ("other", c.c_size_t * 3)]

    kernel = c.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateJobObjectW
    create.argtypes, create.restype = [w.LPVOID, w.LPCWSTR], w.HANDLE
    set_limits = kernel.SetInformationJobObject
    set_limits.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD]
    assign = kernel.AssignProcessToJobObject
    assign.argtypes = [w.HANDLE, w.HANDLE]
    limits = Extended()
    limits.basic.flags = 0x100 | 0x2  # PROCESS_MEMORY | PROCESS_TIME
    limits.basic.times[0] = 10 * 10_000_000
    limits.memory = 512 * 1024 ** 2
    job = create(None, None)  # The process retains this handle until exit.
    if not job or not set_limits(job, 9, c.byref(limits), c.sizeof(limits)) or not assign(job, w.HANDLE(-1)):
        raise c.WinError(c.get_last_error())


if __name__ == "__main__":
    if sys.platform.startswith("linux"):
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 ** 2,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (10, 10))
    elif sys.platform == "win32":
        _windows_limit()
    source = sys.stdin.buffer
    result = extract(sys.argv[1], source if "--seekable" in sys.argv[2:] else source.read(),
                     managed="--managed" in sys.argv[2:])
    output = json.dumps(result)
    if len(output) > 16 * 1024 ** 2:
        raise ValueError
    sys.stdout.write(output)
