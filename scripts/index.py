#!/usr/bin/env python3
"""The index of rule packages: add an entry, verify entries, build the site.

An entry is `packages/<name of the id>/<version>.json`. It is written from the
archive it lists, never by hand, so that anyone can write it again and compare.

    python3 scripts/index.py add URL      download, verify and list an archive
    python3 scripts/index.py verify FILE  verify entries again, all without FILE
    python3 scripts/index.py build DIR    write the site
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PACKAGES = ROOT / "packages"
TOOLS = dict(
    line.split("=", 1)
    for line in (ROOT / "scripts/tools.env").read_text("utf-8").splitlines()
    if line and not line.startswith("#")
)
LIMIT = 64 * 1024 * 1024


class Refused(SystemExit):
    """An archive or entry cannot be listed; the message says why."""


def download(url: str, target: Path, sha256: str | None = None) -> str:
    """Fetch a file over HTTPS and return its SHA-256, which may be demanded."""
    if not url.startswith("https://"):
        raise Refused(f"{url}: an archive is listed by an https address")
    with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310
        content = response.read(LIMIT + 1)
    if len(content) > LIMIT:
        raise Refused(f"{url}: larger than an archive may be")
    found = hashlib.sha256(content).hexdigest()
    if sha256 not in (None, found):
        raise Refused(f"{url}: has the SHA-256 {found}, not {sha256}")
    target.write_bytes(content)
    return found


def tool() -> Path:
    """The MCS tool, held to its checksum."""
    file = ROOT / ".tools" / f"mcs-{TOOLS['MCS_VERSION']}.pyz"
    if not file.is_file():
        file.parent.mkdir(exist_ok=True)
        address = f"https://github.com/axioval/mcs/releases/download/v{TOOLS['MCS_VERSION']}"
        download(f"{address}/mcs.pyz", file, TOOLS["MCS_SHA256"])
    return file


def entries() -> list[dict[str, Any]]:
    return [json.loads(file.read_text("utf-8")) for file in sorted(PACKAGES.glob("*/*.json"))]


def place(package_id: str, version: str) -> Path:
    """Where an entry lies: a readable name, told apart by a part of the id's hash."""
    name = re.sub(r"[^A-Za-z0-9.-]+", "-", package_id).strip("-.")[:80]
    mark = hashlib.sha256(package_id.encode()).hexdigest()[:8]
    return PACKAGES / f"{name}-{mark}" / f"{version}.json"


def pinned(pin: dict[str, str]) -> dict[str, Any]:
    """The entry whose archive carries a pinned definition package."""
    for entry in entries():
        if {key: pin[key] for key in ("id", "version", "digest")} in entry.get("definitions", ()):
            return entry
    raise Refused(
        f"it pins {pin['id']} {pin['version']} ({pin['digest']}), which is not listed; add that first"
    )


def newest(package_id: str) -> dict[str, str]:
    """The pin of the newest listed version of a definition package."""
    found = [
        (order(entry), pin)
        for entry in entries()
        for pin in entry.get("definitions", ()) if pin["id"] == package_id
    ]
    if not found:
        raise Refused(f"its tests read models with {package_id}, which is not listed; add that first")
    return max(found, key=lambda item: item[0])[1]


def mappings(tests: list[dict[str, Any]], known: set[str],
             stated: list[dict[str, str]] | None) -> list[dict[str, str]]:
    """The mappings the tests read their models with, beside the packages `known`. A
    test names only ids: an entry keeps the versions it was listed with, `stated`,
    and a new one takes the newest."""
    named = {name for test in tests for name in test.get("mappings", ())} - known
    if stated is None:
        return [newest(name) for name in sorted(named)]
    if {pin["id"] for pin in stated} != named:
        raise Refused(f"its tests read models with {sorted(named)}, not with what the entry states")
    return stated


def described(url: str, listed: dict[str, Any] | None = None) -> dict[str, Any]:
    """The entry of the archive at `url`, once the MCS tool verifies it: an engine
    accepts it, its tests pass, and its sources evaluate to its documents. An entry
    already `listed` demands its SHA-256 and the mappings it was tested with."""
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary)
        archive = folder / "package.mcs"
        found = download(url, archive, listed and listed["sha256"])
        with zipfile.ZipFile(archive) as opened:
            metadata = json.loads(opened.read("META-INF/mcs.json"))
            if metadata.get("formatVersion") != "0.2.0":
                raise Refused(f"{url}: pack it with the current MCS tool to list it")
            documents = {
                item["path"]: json.loads(opened.read(item["path"]))
                for item in metadata["inventory"]
                if item["role"] in ("ruleset", "definition")
            }
            tests = [
                json.loads(opened.read(item["path"]))
                for item in metadata["inventory"]
                if item["role"] == "test"
            ]
        digests = {item["path"]: "sha256:" + item["sha256"] for item in metadata["inventory"]}
        ruleset = documents.pop("normalized/ruleset.json", None)
        definitions = [
            {
                "id": document["package"]["id"],
                "version": document["package"]["version"],
                "digest": digests[path],
            }
            for path, document in documents.items()
        ]
        used = ruleset["definitionPackages"] if ruleset else []
        carried = {item["id"] for item in definitions}
        needs = [pin for pin in used if type(pin) is dict and pin["id"] not in carried]
        tested = mappings(
            tests,
            carried | {pin["id"] for pin in needs},
            None if listed is None else listed.get("testedWith", []),
        )
        command = [sys.executable, str(tool()), "verify", str(archive)]
        for index, pin in enumerate(needs + tested):
            library = pinned(pin)
            file = folder / f"library-{index}.mcs"
            download(library["url"], file, library["sha256"])
            command += ["--definitions", str(file)]
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        if result.returncode:
            raise Refused(f"{url}: {result.stderr.strip()}")
    package = metadata["package"]
    main = ruleset or next(
        d for d in documents.values() if d["package"]["id"] == package["id"]
    )
    stated = main["package"]
    entry = {
        "id": package["id"],
        "version": package["version"],
        "kind": package["kind"],
        "name": stated["name"],
        "description": stated.get("description"),
        "license": stated.get("license"),
        "repository": stated.get("repository"),
        "schemaVersion": package["schemaVersion"],
        "url": url,
        "sha256": found,
        "ruleset": digests["normalized/ruleset.json"] if ruleset else None,
        "definitions": sorted(definitions, key=lambda item: item["id"]),
        "needs": sorted(needs, key=lambda item: item["id"]),
        "testedWith": tested,
    }
    return {key: value for key, value in entry.items() if value not in (None, [])}


def render(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def add(url: str) -> None:
    entry = described(url)
    file = place(entry["id"], entry["version"])
    if file.is_file() and file.read_text("utf-8") != render(entry):
        raise Refused(f"{file.relative_to(ROOT)} lists another archive; a version never changes")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(render(entry), "utf-8")
    print(file.relative_to(ROOT))


def verify(files: list[Path]) -> None:
    for file in files or sorted(PACKAGES.glob("*/*.json")):
        entry = json.loads(file.read_text("utf-8"))
        if file.resolve() != place(entry["id"], entry["version"]):
            raise Refused(f"{file}: belongs at {place(entry['id'], entry['version'])}")
        if render(described(entry["url"], entry)) != file.read_text("utf-8"):
            raise Refused(f"{file}: is not what `add` writes for its archive")
        print(f"{entry['id']} {entry['version']}: verified")


# The site -------------------------------------------------------------------

TEXTS = {
    "en": {
        "title": "Rule packages",
        "intro": "Rule packages for checking building models, in the format of the "
        '<a href="https://axioval.github.io/mcs/">Model Checking Specification</a>. A package '
        "listed here was read by the engine and passed its own tests. That says nothing about "
        "whether its rules fit your project, and gives it no trust.",
        "ruleset": "Rule set",
        "definitions": "Library",
        "download": "Download",
        "needs": "Needs",
        "format": "Format",
        "other": '<a href="de.html" hreflang="de">Deutsch</a>',
        "data": 'All of this as data: <a href="index.json">index.json</a>.',
    },
    "de": {
        "title": "Regelpakete",
        "intro": "Regelpakete zur Prüfung von Bauwerksmodellen, im Format der "
        '<a href="https://axioval.github.io/mcs/de/">Model Checking Specification</a>. Ein hier '
        "genanntes Paket hat die Engine gelesen, und seine eigenen Tests sind bestanden. Das sagt "
        "nichts darüber, ob seine Regeln zu Ihrem Projekt passen, und verleiht kein Vertrauen.",
        "ruleset": "Regelsatz",
        "definitions": "Bibliothek",
        "download": "Herunterladen",
        "needs": "Braucht",
        "format": "Format",
        "other": '<a href="index.html" hreflang="en">English</a>',
        "data": 'Alles als Daten: <a href="index.json">index.json</a>.',
    },
}
STYLE = """
:root { color-scheme: light dark; }
body { font: 16px/1.5 system-ui, sans-serif; max-width: 46rem; margin: 2rem auto; padding: 0 1rem; }
article { border-top: 1px solid color-mix(in srgb, currentColor 25%, transparent); padding: 1rem 0; }
h2 { font-size: 1.15rem; margin: 0; }
p { margin: .4rem 0; }
code { font-size: .85em; overflow-wrap: anywhere; }
nav { float: right; }
"""


def said(text: dict[str, Any] | None, language: str) -> str:
    if text is None:
        return ""
    return html.escape(text.get("translations", {}).get(language, text["default"]))


def order(entry: dict[str, Any]) -> tuple[Any, ...]:
    """Semantic version order: a pre-release comes before its release."""
    core, _, pre = entry["version"].partition("+")[0].partition("-")
    parts = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split(".")] if pre else []
    return (*(int(part) for part in core.split(".")), not pre, parts)


def page(language: str, listed: list[dict[str, Any]]) -> str:
    words = TEXTS[language]
    newest: dict[str, list[dict[str, Any]]] = {}
    for entry in listed:
        newest.setdefault(entry["id"], []).append(entry)
    articles = []
    for package_id, versions in sorted(newest.items()):
        versions.sort(key=order, reverse=True)
        entry = versions[0]
        links = ", ".join(
            f'<a href="{html.escape(v["url"], quote=True)}">{html.escape(v["version"])}</a>'
            for v in versions
        )
        needs = "".join(
            f"<p>{words['needs']} <code>{html.escape(pin['id'])}</code> {html.escape(pin['version'])}</p>"
            for pin in entry.get("needs", ())
        )
        articles.append(
            f"<article><h2>{said(entry['name'], language)}</h2>"
            f"<p>{words[entry['kind']]} · <code>{html.escape(package_id)}</code></p>"
            f"<p>{said(entry.get('description'), language)}</p>{needs}"
            f"<p>{words['download']}: {links} · {html.escape(entry.get('license', ''))} · "
            f"{words['format']} {html.escape(entry['schemaVersion'])}</p>"
            f"<p><code>sha256:{entry['sha256']}</code></p></article>"
        )
    return (
        f'<!DOCTYPE html>\n<html lang="{language}"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{words['title']}</title><style>{STYLE}</style></head><body>"
        f"<nav>{words['other']}</nav><h1>{words['title']}</h1><p>{words['intro']}</p>"
        f"{''.join(articles)}<p>{words['data']}</p></body></html>\n"
    )


def build(folder: Path) -> None:
    listed = entries()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "index.json").write_text(render({"packages": listed}), "utf-8")
    (folder / "index.html").write_text(page("en", listed), "utf-8")
    (folder / "de.html").write_text(page("de", listed), "utf-8")


def main(arguments: list[str]) -> None:
    match arguments:
        case ["add", url]:
            add(url)
        case ["verify", *files]:
            verify([Path(file) for file in files])
        case ["build", folder]:
            build(Path(folder))
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
