#!/usr/bin/env python3
"""Build sitemap.xml and robots.txt from prepared routes."""
import json, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://nift-experiments.github.io/f1db-catalogue"

def main():
    t0 = time.perf_counter()
    routes = json.loads((ROOT / "generated" / "routes.json").read_text())
    site = json.loads((ROOT / "generated" / "site.json").read_text())
    base = site.get("base_url", BASE)
    urls = []
    for r in routes:
        loc = base + r
        urls.append(f"<url><loc>{loc}</loc><changefreq>monthly</changefreq></url>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n").encode()
    pub = ROOT / "public"
    pub.mkdir(parents=True, exist_ok=True)
    changed = not (pub / "sitemap.xml").exists() or (pub / "sitemap.xml").read_bytes() != xml
    if changed:
        (pub / "sitemap.xml").write_bytes(xml)
    robots = f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n".encode()
    if not (pub / "robots.txt").exists() or (pub / "robots.txt").read_bytes() != robots:
        (pub / "robots.txt").write_bytes(robots)
    rep = {"urls_written": len(urls), "sitemap_files": 1, "total_bytes": len(xml) + len(robots),
           "changed": changed, "seconds": round(time.perf_counter() - t0, 4)}
    (ROOT / "generated" / "sitemap-report.json").write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep))

if __name__ == "__main__":
    main()
