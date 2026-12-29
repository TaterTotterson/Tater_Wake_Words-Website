#!/usr/bin/env python3
"""Build the static Tater Wake Words pages and refresh their public data."""

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import html
import json
import os
from pathlib import Path
import re
from string import Template
import tempfile
import unicodedata
from urllib.error import URLError
from urllib.parse import unquote, urlencode, urlsplit
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public_html"
REPO = "TaterTotterson/Tater-Wake-Words"
RAW_PREFIX = f"/{REPO}/main/"
MANIFEST = f"https://raw.githubusercontent.com{RAW_PREFIX}wake_word_manifest.json"
ISSUES = f"https://api.github.com/repos/{REPO}/issues"
PAGES = {
    "catalog": ("index.html", "Catalog", "Tater Wake Words", "Find ready-to-use wake words for Tater, Home Assistant, and ESPHome."),
    "requests": ("requests/index.html", "Requests", "Wake Word Requests | Tater Wake Words", "Request a wake word and follow its published status."),
    "trainers": ("trainers/index.html", "Trainers", "Wake Word Trainers | Tater Wake Words", "Train your own wake word on Apple Silicon or with NVIDIA or AMD Docker."),
    "compatibility": ("compatibility/index.html", "Compatibility", "Wake Word Compatibility | Tater Wake Words", "Find the right install link and compare wake model, wake boundary, and on-device wake verifier support by satellite."),
}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def public_text(value, maximum=160):
    if not isinstance(value, str):
        return ""
    # Drop control and bidirectional formatting characters from remote names.
    return " ".join("".join(c for c in value if not unicodedata.category(c).startswith("C")).split())[:maximum]


def phrase_key(value):
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = re.sub(r"['’ʼ]", "", normalized)
    words = []
    for character in normalized:
        category = unicodedata.category(character)
        words.append(character if category[0] in "LMN" else " ")
    return " ".join("".join(words).split())


def raw_link(value, kind):
    if not isinstance(value, str) or not value.startswith("https://"):
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.netloc != "raw.githubusercontent.com" or parts.query or parts.fragment:
        return None
    path = unquote(parts.path)
    if not path.startswith(RAW_PREFIX):
        return None
    relative = path[len(RAW_PREFIX):]
    if not re.fullmatch(r"microWakeWordsV[1-9][0-9]*/[^/]+\.json", relative):
        return None
    bundle = relative.endswith(".wake-bundle.json")
    return value if bundle == (kind == "bundle") else None


def model_version(entry):
    value = entry.get("version")
    return value if type(value) is int and value > 0 else None


def normalize_catalog(manifest):
    if not isinstance(manifest, dict) or not isinstance(manifest.get("entries"), list):
        raise ValueError("Wake word manifest has no entries array")
    phrases = defaultdict(list)
    links_seen = set()
    for entry in manifest["entries"]:
        if not isinstance(entry, dict):
            continue
        label = public_text(entry.get("label") or entry.get("name") or entry.get("slug"))
        key = phrase_key(label)
        source = re.fullmatch(r"microWakeWordsV([1-9][0-9]*)", str(entry.get("source", "")))
        if not key or not source:
            continue
        bundle = raw_link(entry.get("bundle_url"), "bundle") or raw_link(entry.get("url"), "bundle")
        esphome = raw_link(entry.get("esphome_url"), "esphome")
        if not esphome and entry.get("model_url"):
            esphome = raw_link(entry.get("url"), "esphome")
        links = {kind: url for kind, url in [("bundle", bundle), ("esphome", esphome)] if url}
        unique = (key, tuple(links.items()))
        if not links or unique in links_seen:
            continue
        links_seen.add(unique)
        language_values = entry.get("trained_languages")
        languages = sorted({
            code.lower() for code in language_values
            if isinstance(code, str) and re.fullmatch(r"[a-zA-Z]{2,3}(?:-[a-zA-Z0-9]{2,8})*", code)
        }) if isinstance(language_values, list) else []
        engines = []
        if esphome or bundle:
            engines.append("microWakeWord")
        if entry.get("openwakeword_model_url"):
            engines.append("openWakeWord")
        nano = entry.get("nanowakeword_model_urls")
        if isinstance(nano, dict):
            engines.extend(f"NanoWakeWord {arch.upper()}" for arch in ("cnn", "gru") if nano.get(arch))
        if entry.get("wake_boundary_available") is True:
            engines.append("Wake boundary")
        if bundle and entry.get("wake_verifier_available") is True:
            engines.append("On-device wake verifier")
        package = {
            "label": label,
            "slug": public_text(entry.get("slug")),
            "generation": int(source.group(1)),
            "revision": model_version(entry),
            "languages": languages,
            "links": links,
            "engines": engines,
        }
        quality = entry.get("quality_url")
        if bundle and quality == bundle.removesuffix(".wake-bundle.json") + ".quality.json":
            package["qualityUrl"] = quality
        phrases[key].append(package)
    if not phrases:
        raise ValueError("Wake word catalog has no valid packages")
    records = []
    for key, versions in phrases.items():
        versions.sort(key=lambda p: (-p["generation"], -(p["revision"] or 0), not bool(p["links"].get("bundle")), p["slug"]))
        preferred = versions[0]["label"]
        records.append({"id": key, "label": preferred, "versions": versions})
    records.sort(key=lambda word: (word["id"] != "hey tater", word["id"]))
    return {"words": records, "checkedAt": now()}


def normalize_requests(issues, catalog):
    by_phrase = {word["id"]: word for word in catalog["words"]}
    slug_to_id = {
        package["slug"]: word["id"] for word in catalog["words"] for package in word["versions"]
        if package["slug"] and "bundle" in package["links"]
    }
    records = []
    for issue in issues:
        if not isinstance(issue, dict) or "pull_request" in issue or type(issue.get("number")) is not int:
            continue
        title = public_text(issue.get("title"), 240)
        # The watcher accepts mww: titles, including unlabelled requests.
        if not re.match(r"mww:\s*", title, flags=re.I):
            continue
        phrase = public_text(re.sub(r"^(?:mww:\s*)+", "", title, flags=re.I))
        if not phrase:
            continue
        labels = {label.get("name") for label in issue.get("labels", []) if isinstance(label, dict)}
        word_id = phrase_key(phrase)
        if word_id not in by_phrase:
            slug = re.sub(r"[^a-z0-9_]+", "", re.sub(r"\s+", "_", unicodedata.normalize("NFKC", phrase).lower())).strip("_")
            word_id = slug_to_id.get(slug)
        if "mww-added" in labels:
            status = "available"
        elif "mww-failed" in labels:
            status = "attention"
        elif issue.get("state") == "closed":
            status = "closed"
        elif "mww-processing" in labels:
            status = "progress"
        else:
            status = "queued"
        word = by_phrase.get(word_id)
        records.append({
            "number": issue["number"],
            "phrase": word["label"] if word and status == "available" else phrase,
            "status": status,
            "updatedAt": public_text(issue.get("updated_at"), 36),
            "wordId": word_id if status == "available" and word else None,
        })
    return {"requests": records, "checkedAt": now()}


def read_remote_json(url, github_api=False):
    headers = {"User-Agent": "TaterWakeWordsWebsite/1.0", "Accept": "application/json"}
    if github_api:
        headers["Accept"] = "application/vnd.github+json"
        token = os.environ.get("TATER_WAKE_GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
    with urlopen(Request(url, headers=headers), timeout=15) as response:
        return json.load(response)


def fetch_issues():
    # All open requests, plus the 100 most recently updated closed GitHub issues.
    issues = []
    for state in ("open", "closed"):
        for page in range(1, 21):
            args = urlencode({"state": state, "per_page": 100, "page": page, "sort": "updated", "direction": "desc"})
            batch = read_remote_json(f"{ISSUES}?{args}", github_api=True)
            if not isinstance(batch, list):
                raise ValueError("Unexpected GitHub issues response")
            issues.extend(batch)
            if state == "closed" or len(batch) < 100:
                break
        else:
            raise ValueError("Open request snapshot exceeded its pagination limit")
    return issues


def write_text(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    # Keep the previous file intact if building or reading upstream fails.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as pending:
        pending.write(contents)
    source = Path(pending.name)
    try:
        source.chmod(0o644)
        source.replace(path)
    finally:
        source.unlink(missing_ok=True)


def write_data(output, name, payload):
    write_text(output / "data" / f"{name}.json", json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")


def read_data(output, name):
    return json.loads((output / "data" / f"{name}.json").read_text(encoding="utf-8"))


def render_pages(output):
    layout = Template((ROOT / "templates" / "layout.html").read_text(encoding="utf-8"))
    assets = {
        name: f"assets/{name}?v={hashlib.sha256((PUBLIC / 'assets' / name).read_bytes()).hexdigest()[:16]}"
        for name in ("site.css", "site.js", "compatibility.css")
    }
    for current, (relative, _, title, description) in PAGES.items():
        base = "" if current == "catalog" else "../"
        navigation = " ".join(
            f'<a href="{base}{path}"' + (' aria-current="page"' if key == current else "") + f">{html.escape(label)}</a>"
            for key, (path, label, _, _) in PAGES.items()
        )
        body = Template((ROOT / "templates" / f"{current}.html").read_text(encoding="utf-8")).substitute(base=base)
        page_styles = f'\n  <link rel="stylesheet" href="{base}{assets["compatibility.css"]}">' if current == "compatibility" else ""
        result = layout.substitute(base=base, title=html.escape(title), description=html.escape(description),
                                   navigation=navigation, page=current, body=body, page_styles=page_styles,
                                   stylesheet=base + assets["site.css"], script=base + assets["site.js"])
        write_text(output / relative, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PUBLIC)
    parser.add_argument("--catalog-file", type=Path, help="Use a local upstream wake_word_manifest.json rather than fetching it")
    parser.add_argument("--offline", action="store_true", help="Rebuild the pages using the last published data snapshots")
    args = parser.parse_args()
    if args.offline and args.catalog_file:
        parser.error("--offline and --catalog-file cannot be combined")
    render_pages(args.output)
    if args.offline:
        catalog = read_data(args.output, "catalog")
        requests = read_data(args.output, "requests")
    else:
        try:
            source = json.loads(args.catalog_file.read_text(encoding="utf-8")) if args.catalog_file else read_remote_json(MANIFEST)
            catalog = normalize_catalog(source)
            write_data(args.output, "catalog", catalog)
        except (ValueError, OSError, URLError) as error:
            print(f"Could not refresh the catalog ({error}); using the previous snapshot.")
            catalog = read_data(args.output, "catalog")
        try:
            requests = normalize_requests(fetch_issues(), catalog)
            write_data(args.output, "requests", requests)
        except (ValueError, OSError, URLError) as error:
            print(f"Could not refresh request status ({error}); keeping the previous snapshot.")
            requests = read_data(args.output, "requests")
    print(f"Built {len(catalog['words'])} unique phrases and {len(requests['requests'])} request statuses.")


if __name__ == "__main__":
    main()
