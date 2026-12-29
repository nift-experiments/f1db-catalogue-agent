#!/usr/bin/env python3
"""Demonstrate that verify.py detects deliberately injected defects and that restoration is exact."""
import hashlib, json, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
PUB = ROOT / "public"

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def run_verify():
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        out = f.name
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "verify.py"), "--out", out], cwd=ROOT, text=True, capture_output=True)
    try:
        rep = json.loads(Path(out).read_text())
    except Exception:
        rep = {"issues": [p.stderr[-500:]]}
    Path(out).unlink(missing_ok=True)
    return p.returncode, rep

def main():
    results = []
    failures = []
    def scenario(name, apply_fn, restore_fn):
        rc, rep = run_verify()
        backup_state = restore_fn["before"]
        apply_fn()
        bad_rc, bad = run_verify()
        restore_fn["restore"]()
        restored_ok = all(sha(p) == h for p, h in backup_state)
        after_rc, after = run_verify()
        detected = bad_rc != 0
        ok = detected and restored_ok and after_rc == 0
        results.append({"name": name, "detected": detected, "issues": bad.get("issues", [])[:3],
                        "restored_exactly": restored_ok, "baseline_ok_after": after_rc == 0, "ok": ok})
        if not ok: failures.append(name)

    page = PUB / "drivers" / "max-verstappen" / "index.html"
    raw = page.read_bytes(); h = sha(page)
    scenario("missing page output", lambda: page.unlink(), {"before": [(page, h)], "restore": lambda: page.write_bytes(raw)})
    idx = PUB / "index.html"; raw_i = idx.read_bytes(); h_i = sha(idx)
    scenario("broken internal link", lambda: idx.write_text(raw_i.decode().replace('href="/seasons/"', 'href="/missing-seasons/"', 1)),
             {"before": [(idx, h_i)], "restore": lambda: idx.write_bytes(raw_i)})
    search = PUB / "search" / "index.json"; raw_s = search.read_bytes(); h_s = sha(search)
    def corrupt_search():
        entries = json.loads(raw_s); search.write_text(json.dumps(entries[:-1]))
    scenario("search index count mismatch", corrupt_search, {"before": [(search, h_s)], "restore": lambda: search.write_bytes(raw_s)})
    sitemap = PUB / "sitemap.xml"; raw_m = sitemap.read_bytes(); h_m = sha(sitemap)
    def corrupt_sitemap():
        t = raw_m.decode(); i = t.find("<url>"); j = t.find("</url>", i) + len("</url>")
        sitemap.write_text(t[:i] + t[j:])
    scenario("sitemap URL count mismatch", corrupt_sitemap, {"before": [(sitemap, h_m)], "restore": lambda: sitemap.write_bytes(raw_m)})
    scenario("content spot-check mismatch", lambda: page.write_text(raw.decode().replace("Max", "Defect")),
             {"before": [(page, h)], "restore": lambda: page.write_bytes(raw)})
    rep = {"ok": not failures, "scenarios": results, "failures": failures}
    (ROOT / "verification").mkdir(exist_ok=True)
    (ROOT / "verification" / "negative-controls.json").write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep, indent=2))
    if failures: sys.exit(1)

if __name__ == "__main__":
    main()
