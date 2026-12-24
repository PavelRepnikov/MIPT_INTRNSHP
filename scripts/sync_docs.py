"""Copy published documentation into docs/ and build the offline reader."""

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import unicodedata
import xml.etree.ElementTree as ET
from collections import defaultdict
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit, urlunsplit

if __package__:
    from . import results
    from .layout import ASSIGNMENT, GROUPS, public
else:
    import results
    from layout import ASSIGNMENT, GROUPS, public

DOCS = Path("docs")
HOME = DOCS / "README.md"
CATALOG = DOCS / "CATALOG.md"
READER = DOCS / "index.html"
ASSETS = DOCS / "_reader"
SUPPORT = {ASSETS / file for file in ("layout.html.in", "read.js", "style.css")}
SUPPORT.update({DOCS / ".gitattributes", DOCS / "results.csv"})
# Authored guides. The original signed protocol remains available via lab.py.
ORIGINALS = {
    HOME,
    DOCS / "CODE_TOUR.md",
    DOCS / "DEVELOPMENT.md",
    DOCS / "PROTOCOL.md",
    DOCS / "PREFLIGHT.md",
    DOCS / "RESULTS.md",
    DOCS / "RESULTS_RU.md",
    DOCS / "REPRODUCE.md",
    DOCS / "GITHUB.md",
    DOCS / "STRUCTURE.md",
    DOCS / "results.html",
    DOCS / "stackcube.html",
}
SECTIONS = {
    "": "Как читать результаты",
    "pilots": "Автономные пилоты",
    "discovery": "01 · Самостоятельный поиск",
    "lessons": "02 · Перенос гипотез",
    "intent": "03 · Прогноз движения",
    "retention": "04 · Сохранение навыка",
    "contrast": "05 · Самопроверка и парные примеры",
    "engineering": "Инженерные эксперименты",
    "studies": "Основное исследование",
    "src": "Код и инфраструктура",
    "examples": "Примеры программ",
    "tests": "Тесты",
    "scripts": "Инструменты проекта",
    "search": "Поиск программ",
    "benchmarks": "Задачи",
    "experiments": "Разработка и сравнения",
    "collection": "Параллельное исполнение",
    "study": "План и регистрация",
    "report": "Основное исследование и анализ",
    "wrist": "Камера на кисти",
    "quartet": "Распределение бюджета",
    "recovery": "Самостоятельное исправление",
    "guard": "Правка одной ветки",
    "rewind": "Восстановление при вставке",
    "joint": "Захват и выравнивание",
    "cross": "Перенос между задачами",
    "references": "Литература",
}
TITLES = {
    "README.md": "Документация проекта",
    "PROJECT.md": "О проекте",
    "DEVELOPMENT.md": "Полное техническое руководство",
    "PLAN.md": "План и ход исследования",
    "results.html": "Сравнить методы на одних сценах",
    "PREFLIGHT.md": "Проверка окружения (EN)",
    "PROTOCOL.md": "Протокол исследования (EN)",
    "CODE_TOUR.md": "Как программа управляет роботом (EN)",
    "START_HERE.md": "Один пример по шагам",
    "RESULTS.md": "Подробные результаты (EN)",
    "RESULTS_RU.md": "Результаты простыми словами",
    str(ASSIGNMENT): "Исходное задание МФТИ",
    "experiments/results/development.html": "Development runs",
    "experiments/results/discovery/searches.html": "Autonomous discovery runs",
    "intent/intent.pdf": "Does Checking a Robot Program’s Motion Forecast Help It Solve the Task?",
    "retention/retention.pdf": "Which Failed Robot Program Should an Agent Revise?",
    "contrast/contrast.pdf": "Can a Robot Program Tell When Its Own Edit Worked?",
    "lessons/lessons.pdf": "Can a Robot Coding Agent Transfer a Hypothesis?",
    "guard/REVIEW.txt": "Review the branch restriction archive",
    "recovery/REVIEW.txt": "Review the autonomous repair archive",
}
TITLES = {str(public(Path(name))): text for name, text in TITLES.items()}
FRONT = (
    "README.md",
    "RESULTS_RU.md",
    "results.html",
    "START_HERE.md",
    "REPRODUCE.md",
    "STRUCTURE.md",
    "GITHUB.md",
    "PROJECT.md",
    "CATALOG.md",
)
ATTR = re.compile(r'\b(href|src)="([^"]*)"')
HEADING = re.compile(r"<(h[1-6])>(.*?)</\1>", re.DOTALL)


def git_files():
    names = subprocess.check_output(["git", "ls-files", "-z"]).decode().split("\0")
    return {Path(name) for name in names if name}


def local_path(source, url):
    parts = urlsplit(url)
    if parts.scheme or parts.netloc:
        return None
    if not parts.path:
        return source
    return Path(os.path.normpath(source.parent / unquote(parts.path)))


def relative_url(target, dest, url=""):
    parts = urlsplit(url)
    path = quote(os.path.relpath(target, dest.parent))
    if parts.path.endswith("/"):
        path += "/"
    return urlunsplit(("", "", path, parts.query, parts.fragment))


def markdown(data, *, xml=False):
    args = ["cmark-gfm", "-e", "table", "-e", "strikethrough", "-e", "autolink", "-e", "tasklist"]
    if xml:
        args += ["-t", "xml", "--sourcepos"]
    else:
        # Keep the authored <details> sections. The reader runs only local scripts.
        args += ["--unsafe", "-e", "tagfilter"]
    return subprocess.check_output(args, input=data)


def copy_markdown(data, source, copies):
    """Edit only real link destinations, using CommonMark's byte offsets."""
    lines = data.splitlines(keepends=True)
    edits = []
    for node in ET.fromstring(markdown(data, xml=True)).iter():
        if "destination" not in node.attrib:
            continue
        url = node.attrib["destination"]
        target = local_path(source, url)
        if target is None or not urlsplit(url).path:
            continue
        # Three byte-checked guides link to the original evaluator next door.
        # The public mirror must work without following a Git symlink on GitHub.
        if target.parts[:2] == ("pilots", "evaluator"):
            target = Path("src", *target.parts[1:])
        new = relative_url(copies.get(target, target), copies[source], url)
        if new == url:
            continue
        # The project uses inline links and images. Fail loudly on a new syntax
        # rather than changing a reference label or an example in a code block.
        position = node.get("sourcepos", "0:0-0:0")
        row, stop = map(int, position.split("-")[-1].split(":"))
        start = stop - len(url.encode()) - 1
        if not row or lines[row - 1][start - 2 : stop] != b"](" + url.encode() + b")":
            raise ValueError(f"{source} at {position} needs an inline link for {url}")
        edits.append((row - 1, start, stop - 1, new.encode()))
    for i, start, end, new in sorted(edits, reverse=True):
        lines[i] = lines[i][:start] + new + lines[i][end:]
    return b"".join(lines)


class Viewer(HTMLParser):
    """Find files linked by a viewer without parsing the inline experiment data."""

    def __init__(self, path, source):
        super().__init__()
        self.links = set()
        self.path = path
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attrs):
        for attr, url in attrs:
            if attr in {"href", "src", "poster"} and url:
                target = local_path(self.path, url)
                if target is not None:
                    self.links.add(target)


def inventory(tracked):
    """Use published files only. A generated viewer also needs its linked tables."""
    public = {p for p in tracked if DOCS not in p.parents}
    files = {
        p for p in public if p.suffix in {".md", ".pdf", ".tex", ".txt", ".mp4", ".png", ".svg"}
    }
    # Keep the byte-preserving rule for recorded programs. The native StackCube
    # guide links the saved replies alongside its two movies.
    files.update(
        public
        & {
            Path("engineering/wrist/.gitattributes"),
            Path("engineering/rewind/.gitattributes"),
            Path("engineering/joint/.gitattributes"),
            Path("benchmarks/search/stack.json"),
        }
    )
    links = set()
    for path in sorted(public):
        if path.suffix != ".html":
            continue
        # Source templates contain an unfilled JSON placeholder.
        source = path.read_text(encoding="utf-8")
        if re.search(r'type="application/json"[^>]*>__', source):
            continue
        files.add(path)
        links.update(Viewer(path, source).links)
    # The per-step goal table uses lossless compression to retain every signed margin.
    files.update(
        p
        for p in links
        if p.suffix in {".csv", ".json"} or p == Path("pilots/intent/conditions/margins.jsonl.xz")
    )
    if missing := links - files:
        raise ValueError(f"Viewer links outside the library: {sorted(missing)}")
    if missing := files - public:
        raise ValueError(f"Untracked or missing viewer assets: {sorted(missing)}")
    copies = {p: DOCS / ("PROJECT.md" if p == Path("README.md") else p) for p in files}
    outputs = set(copies.values())
    if outputs & (ORIGINALS | SUPPORT | {READER, CATALOG}) or len(outputs) != len(files):
        raise ValueError("A mirror path collides with an existing document")
    return copies


def section(path):
    key = path.parts[0] if len(path.parts) > 1 else ""
    if key in GROUPS and len(path.parts) > 2:
        key = path.parts[1]
    return SECTIONS.get(key, key.replace("_", " ").capitalize())


def order(path):
    """Keep the starting page and guide for each study at the top of its group."""
    relative = path.relative_to(DOCS)
    groups = list(SECTIONS.values())
    group = section(relative)
    return (
        groups.index(group) if group in groups else len(groups),
        FRONT.index(str(relative)) if str(relative) in FRONT else len(FRONT),
        relative.name != "README.md",
        len(relative.parts),
        relative,
    )


def title(path):
    relative = path.relative_to(DOCS)
    if str(relative) in TITLES:
        return TITLES[str(relative)]
    if path.suffix == ".md":
        match = re.search(r"^# (.+)$", path.read_text(encoding="utf-8"), re.MULTILINE)
        if not match:
            raise ValueError(f"{path} needs a level-one heading")
        return match[1]
    if path.suffix == ".html":
        with path.open(encoding="utf-8") as stream:
            match = re.search(r"<title>(.*?)</title>", stream.read(8192))
            return html.unescape(match[1]) if match else path.name
    if path.suffix == ".pdf":
        tex = path.with_suffix(".tex")
        if path.name == "development.pdf":
            tex = path.with_name("study.tex")
        if tex.exists():
            match = re.search(r"\\icmltitle\{(.*?)}", tex.read_text(encoding="utf-8"))
            if match:
                return match[1]
    return "Paper source" if path.suffix == ".tex" else path.name


def catalog(pages):
    groups = defaultdict(list)
    for path in sorted(pages, key=order):
        name = path.relative_to(DOCS)
        groups[section(name)].append(f"- [{title(path)}]({relative_url(path, CATALOG)}) · `{name}`")
    lines = [
        "# Каталог документации",
        "",
        "[С чего начать](README.md) · [Поиск по тексту без сети](index.html)",
        "",
        (
            "Здесь собраны руководства, журналы экспериментов, статьи и исходники TeX. "
            "Ссылки на внешние публикации есть в [библиографии](references/README.md)."
        ),
        "",
    ]
    lines.extend([" · ".join(f"[{s}](#{slug(s)})" for s in groups), ""])
    for label in groups:
        lines.extend([f"## {label}", "", *groups[label], ""])
    return "\n".join(lines)


def slug(text):
    """GitHub-style heading fragment, retaining letters, numbers and combining marks."""
    return "".join(
        c for c in text.lower() if c in " -_" or unicodedata.category(c)[0] in "LNM"
    ).replace(" ", "-")


def reader_page(path, data, copies, available, anchors, refs):
    ids = set()
    anchors[path] = ids
    name = path.relative_to(DOCS)

    def heading(match):
        level, contents = match.groups()
        base = slug(html.unescape(re.sub(r"<[^>]*>", "", contents)))
        key = base
        n = 0
        while key in ids:
            n += 1
            key = f"{base}-{n}"
        ids.add(key)
        return f'<{level} id="{key}">{contents}</{level}>'

    def relocate(match):
        attr, raw = match.groups()
        url = html.unescape(raw)
        target = local_path(path, url)
        if target is None:
            return match[0]
        if target not in available:
            raise ValueError(f"{path} links to missing file {url}")
        # Keep the original protocol unchanged while navigating within the copies.
        target = copies.get(target, target)
        if target.suffix == ".md":
            fragment = urlsplit(url).fragment
            if fragment:
                refs.append((path, target, unquote(fragment)))
            link = "#" + quote(str(target.relative_to(DOCS)))
            if fragment:
                link += "#" + fragment
        else:
            link = relative_url(target, READER, url)
        return f'{attr}="{html.escape(link, quote=True)}"'

    body = markdown(data).decode()
    if "</template" in body.lower():
        raise ValueError(f"Unexpected closing template in {path}")
    body = HEADING.sub(heading, ATTR.sub(relocate, body))
    return (
        f'<template data-page="{html.escape(str(name))}" '
        f'data-title="{html.escape(TITLES.get(str(name), ""))}" '
        f'data-section="{html.escape(section(name))}">\n{body}</template>'
    )


def build_reader(texts, copies, available):
    anchors, refs = {}, []
    bodies = [
        reader_page(path, texts[path], copies, available, anchors, refs)
        for path in sorted(texts, key=order)
    ]
    for source, target, key in refs:
        if key not in anchors[target]:
            raise ValueError(f"Missing heading from {source}: {target}#{key}")
    shell = (ASSETS / "layout.html.in").read_text(encoding="utf-8")
    if shell.count("<!-- PAGES -->") != 1:
        raise ValueError("The offline reader template needs one PAGES marker")
    return shell.replace("<!-- PAGES -->", "\n".join(bodies)).encode()


def sync(check):
    tracked = git_files()
    for path in ORIGINALS | SUPPORT:
        if not path.is_file():
            raise ValueError(f"Missing documentation source: {path}")
    copies = inventory(tracked)
    docs = set(copies.values()) | ORIGINALS
    pages = {
        p for p in docs if p.suffix in {".md", ".html", ".pdf", ".tex"} or p.name == "REVIEW.txt"
    }
    problems = []
    updated = 0

    def write(path, data):
        nonlocal updated
        if path.is_symlink() or path.parent.resolve() != path.parent.absolute():
            raise ValueError(f"Refusing to write through a symlink: {path}")
        if path.is_file() and path.read_bytes() == data:
            return
        if check:
            problems.append(f"Missing or out of date: {path}")
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        updated += 1

    texts = {p: p.read_bytes() for p in ORIGINALS if p.suffix == ".md"}
    for src, dst in sorted(copies.items()):
        if src.is_symlink():
            raise ValueError(f"Unexpected symlink: {src}")
        data = src.read_bytes()
        if src.suffix == ".md":
            data = texts[dst] = copy_markdown(data, src, copies)
        write(dst, data)

    papers = sorted(set(Path("references").glob("*.pdf")) - tracked)
    for path in papers:
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")
        data = path.read_bytes()
        if not data.startswith(b"%PDF-"):
            raise ValueError(f"Expected a downloaded PDF at {path}")
        write(DOCS / path, data)

    expected = docs | SUPPORT | {READER, CATALOG}
    for path in sorted(tracked - expected):
        if DOCS in path.parents:
            problems.append(f"Obsolete or unclassified file: {path}")
    # Missing copies cannot supply titles to the catalog in check mode.
    if not problems:
        texts[CATALOG] = catalog(pages).encode()
        write(CATALOG, texts[CATALOG])
        available = expected | {p for p in tracked if p.is_file()}
        directories = {parent for p in available for parent in p.parents}
        write(READER, build_reader(texts, copies, available | directories))

    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    print(
        f"{len(pages)} documents, {len(texts)} searchable pages, "
        f"{len(papers)} local papers, {updated} files updated."
    )
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report differences without writing")
    args = parser.parse_args()
    os.chdir(Path(__file__).resolve().parents[1])
    if not shutil.which("cmark-gfm"):
        parser.error("Install the cmark-gfm CLI to rebuild or check docs/")
    try:
        results.update(check=args.check)
        return sync(args.check)
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    sys.exit(main())
