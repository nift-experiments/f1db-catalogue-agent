#!/usr/bin/env python3
"""Correctness verification for the F1DB Nift catalogue."""
from __future__ import annotations
import argparse, html, json, re, sys, time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUB = ROOT / "public"

def route_file(route):
    if route == "/": return PUB / "index.html"
    return PUB / route.strip("/") / "index.html"

def parse_html(text):
    title = re.search(r"<title>(.*?)</title>", text, re.S)
    desc = re.search(r'<meta name="description" content="([^"]*)"', text)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", text, re.S)
    links = re.findall(r'(?:href|src)="([^"]+)"', text)
    jsonld = re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)
    return {
        "title": html.unescape(title.group(1).strip()) if title else "",
        "desc": html.unescape(desc.group(1)) if desc else "",
        "h1": bool(h1), "links": links, "jsonld": jsonld,
        "lang": bool(re.search(r'<html[^>]+lang="en"', text)),
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "verification-report.json"))
    ap.add_argument("--skip-links", action="store_true")
    a = ap.parse_args()
    t0 = time.perf_counter()
    routes = json.loads((ROOT / "generated" / "routes.json").read_text())
    site = json.loads((ROOT / "generated" / "site.json").read_text())
    entries = json.loads((ROOT / "generated" / "search-entries.json").read_text())
    stats = json.loads((ROOT / "generated" / "stats.json").read_text())
    issues = []
    # 1. route/output parity
    html_files = sorted(p for p in PUB.rglob("*.html"))
    expected = {route_file(r) for r in routes}
    actual = set(html_files)
    missing = sorted(str(p.relative_to(ROOT)) for p in expected - actual)
    extra = sorted(str(p.relative_to(ROOT)) for p in actual - expected)
    if missing: issues.append(f"missing output pages: {len(missing)}")
    if extra: issues.append(f"unexpected output pages: {len(extra)}")
    # 2. context files exist for every tracked page
    tracked = json.loads((ROOT / ".nift" / "tracked.json").read_text())["tracked"]
    ctx_missing = [t["name"] for t in tracked if not (ROOT / "generated" / "ctx" / (t["name"].replace("/", "__") + ".json")).exists()]
    if ctx_missing: issues.append(f"missing contexts: {len(ctx_missing)}")
    # 3. parse every page
    kinds = Counter()
    links = Counter()
    broken = defaultdict(list)
    no_h1, no_desc, no_title, no_lang, bad_jsonld = [], [], [], [], []
    for route in routes:
        f = route_file(route)
        if not f.exists():
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        info = parse_html(text)
        ctx = json.loads((ROOT / "generated" / "ctx" / (route.strip("/").replace("/", "__") + ("__" if route != "/" else "") + ".json")).read_text()) if False else None
        if not info["h1"]: no_h1.append(route)
        if not info["desc"]: no_desc.append(route)
        if not info["title"]: no_title.append(route)
        if not info["lang"]: no_lang.append(route)
        for j in info["jsonld"]:
            try: json.loads(j)
            except Exception: bad_jsonld.append(route)
        for link in info["links"]:
            if not link or link.startswith(("http://", "https://", "mailto:", "tel:", "#", "data:", "javascript:")):
                continue
            clean = link.split("#")[0].split("?")[0]
            if not clean.startswith("/"):
                # relative link resolved against route dir
                base = route if route.endswith("/") else route.rsplit("/", 1)[0] + "/"
                from urllib.parse import urljoin
                clean = urljoin(base, clean)
            links[clean] += 1
    if no_h1: issues.append(f"pages without h1: {len(no_h1)}")
    if no_desc: issues.append(f"pages without meta description: {len(no_desc)}")
    if no_title: issues.append(f"pages without title: {len(no_title)}")
    if no_lang: issues.append(f"pages without html lang: {len(no_lang)}")
    if bad_jsonld: issues.append(f"invalid JSON-LD blocks: {len(bad_jsonld)}")
    if not a.skip_links:
        for clean in links:
            target = PUB / clean.lstrip("/")
            if clean.endswith("/"):
                target = target / "index.html"
            elif target.is_dir():
                target = target / "index.html"
            if not target.exists():
                broken[clean].append(links[clean])
        if broken:
            issues.append(f"broken internal links: {len(broken)} targets")
    # 4. search + sitemap parity
    search_file = PUB / "search" / "index.json"
    search_ok = search_file.exists()
    search_entries = len(json.loads(search_file.read_text())) if search_ok else 0
    if search_entries != len(entries): issues.append(f"search index entry mismatch {search_entries} != {len(entries)}")
    sitemap_file = PUB / "sitemap.xml"
    sitemap_urls = re.findall(r"<loc>(.*?)</loc>", sitemap_file.read_text()) if sitemap_file.exists() else []
    if len(sitemap_urls) != len(routes): issues.append(f"sitemap URL count mismatch {len(sitemap_urls)} != {len(routes)}")
    # 5. content spot checks from authentic dataset
    expected_counts = stats["counts"]
    spot = {}
    checks = {
        "driver_page_max": (PUB / "drivers" / "max-verstappen" / "index.html", "Max"),
        "constructor_page_ferrari": (PUB / "constructors" / "ferrari" / "index.html", "Ferrari"),
        "circuit_page_monaco": (PUB / "circuits" / "monaco" / "index.html", "Monaco"),
        "season_2026": (PUB / "seasons" / "2026" / "index.html", "2026"),
        "race_2026_abu_dhabi": (PUB / "races" / "2026-23-abu-dhabi" / "index.html", "Abu Dhabi"),
        "search_page": (PUB / "search" / "index.html", "search-input"),
    }
    for key, (f, needle) in checks.items():
        ok = f.exists() and needle in f.read_text(errors="replace")
        spot[key] = ok
        if not ok: issues.append(f"spot check failed: {key}")
    # 6. entity counts: output dirs count
    dir_counts = {}
    for name, path in [("seasons", "seasons"), ("standings", "standings"), ("drivers", "drivers"),
                       ("constructors", "constructors"), ("circuits", "circuits"), ("grands_prix", "grands-prix"),
                       ("engines", "engines"), ("engine_manufacturers", "engine-manufacturers"),
                       ("tyre_manufacturers", "tyre-manufacturers")]:
        dir_counts[name] = len(list((PUB / path).glob("*/index.html")))
    if dir_counts["seasons"] != expected_counts["seasons"]: issues.append("season page count mismatch")
    if dir_counts["drivers"] != expected_counts["drivers"]: issues.append("driver page count mismatch")
    if dir_counts["constructors"] != expected_counts["constructors"]: issues.append("constructor count mismatch")
    if dir_counts["circuits"] != expected_counts["circuits"]: issues.append("circuit count mismatch")
    if dir_counts["grands_prix"] != expected_counts["grands_prix"]: issues.append("grand prix count mismatch")
    if dir_counts["engines"] != expected_counts["engines"]: issues.append("engine count mismatch")
    if dir_counts["engine_manufacturers"] != expected_counts["engine_manufacturers"]: issues.append("engine manufacturer count mismatch")
    if dir_counts["tyre_manufacturers"] != expected_counts["tyre_manufacturers"]: issues.append("tyre manufacturer count mismatch")
    size_bytes = sum(p.stat().st_size for p in PUB.rglob("*") if p.is_file())
    rep = {
        "ok": not issues, "issues": issues,
        "routes": len(routes), "html_files": len(html_files), "missing": len(missing), "extra": len(extra),
        "ctx_missing": len(ctx_missing), "links_checked": len(links), "broken_link_targets": len(broken),
        "broken_links": {k: v for k, v in list(sorted(broken.items()))[:100]},
        "no_h1": len(no_h1), "no_desc": len(no_desc), "no_title": len(no_title), "no_lang": len(no_lang),
        "bad_jsonld": len(bad_jsonld), "search_entries": search_entries, "sitemap_urls": len(sitemap_urls),
        "dir_counts": dir_counts, "spot_checks": spot, "output_bytes": size_bytes,
        "seconds": round(time.perf_counter() - t0, 3),
        "mode": site.get("mode"),
    }
    Path(a.out).write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps({"ok": rep["ok"], "issues": rep["issues"], "routes": rep["routes"],
                      "broken_link_targets": rep["broken_link_targets"], "seconds": rep["seconds"]}, indent=2))
    if issues:
        sys.exit(1)

if __name__ == "__main__":
    main()
