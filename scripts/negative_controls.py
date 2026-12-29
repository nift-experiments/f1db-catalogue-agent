#!/usr/bin/env python3
"""Demonstrate that verify.py detects deliberately injected defects and that restoration is exact."""
from __future__ import annotations
import hashlib, json, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUB = ROOT / "public"
CTX = ROOT / "generated" / "ctx"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run_verify(cache=None, write_cache=None):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        out = f.name
    cmd = [sys.executable, str(ROOT / "scripts" / "verify.py"), "--out", out]
    if cache:
        cmd += ["--source-cache", cache]
    if write_cache:
        cmd += ["--write-source-cache", write_cache]
    p = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    try:
        rep = json.loads(Path(out).read_text())
    except Exception:
        rep = {"issues": [p.stderr[-500:] or p.stdout[-500:]], "ok": False}
    Path(out).unlink(missing_ok=True)
    return p.returncode, rep


def main():
    t0 = time.perf_counter()
    results = []
    failures = []
    fd, cache = tempfile.mkstemp(prefix="f1db-verify-cache-", suffix=".pkl")
    Path(cache).unlink(missing_ok=True)
    try:
        base_rc, base_rep = run_verify(write_cache=cache)
        if base_rc != 0 or not base_rep.get("ok"):
            sys.stderr.write("baseline verification failed before negative controls:\n")
            sys.stderr.write(json.dumps({"issues": base_rep.get("issues")}, indent=2) + "\n")
            sys.exit(2)

        def scenario(name, expect, mutate_fn):
            backups = {}

            def backup(path):
                path = Path(path)
                if path not in backups:
                    backups[path] = path.read_bytes()
                return backups[path]

            mutate_fn(backup)
            bad_rc, bad = run_verify(cache=cache)
            restore_ok = True
            for path, raw in backups.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            for path, raw in backups.items():
                if sha(path) != hashlib.sha256(raw).hexdigest():
                    restore_ok = False
            issues_text = " ".join(bad.get("issues", []))
            detected = bad_rc != 0 and bool(bad.get("issues")) and any(e.lower() in issues_text.lower() for e in expect)
            ok = detected and restore_ok
            results.append({"name": name, "expected_issue": expect, "detected": detected,
                            "issues": bad.get("issues", [])[:4], "restored_exactly": restore_ok,
                            "baseline_ok_after": restore_ok, "ok": ok})
            if not ok:
                failures.append(name)

        def edit_text(path, old, new, count=1):
            def fn(backup):
                backup(path)
                text = Path(path).read_text(encoding="utf-8")
                if old not in text:
                    raise AssertionError(f"mutation anchor not found in {path}: {old!r}")
                Path(path).write_text(text.replace(old, new, count), encoding="utf-8")
            return fn

        def mutate_json(path, mutator):
            def fn(backup):
                backup(path)
                data = json.loads(Path(path).read_text(encoding="utf-8"))
                mutator(data)
                Path(path).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            return fn

        scenario("missing page output", ["missing output pages"], lambda backup: (backup(PUB / "drivers" / "max-verstappen" / "index.html"), (PUB / "drivers" / "max-verstappen" / "index.html").unlink())[1])
        scenario("broken internal link", ["links"], edit_text(PUB / "index.html", 'href="/seasons/"', 'href="/missing-seasons/"', 1))
        scenario("broken internal link fragment", ["links"], edit_text(PUB / "index.html", 'href="#main"', 'href="#missing-fragment"', 1))
        scenario("race result time corruption", ["html content"], edit_text(PUB / "races" / "2026-23-abu-dhabi" / "index.html", "1:27:36.635", "1:27:36.999", 1))
        scenario("driver standings points corruption", ["html content"], edit_text(PUB / "standings" / "2026" / "index.html", '<td class="num">442</td>', '<td class="num">441</td>', 1))
        scenario("constructor standings points corruption", ["html content"], edit_text(PUB / "standings" / "2026" / "index.html", '<td class="num">736</td>', '<td class="num">735</td>', 1))
        scenario("qualifying lap time corruption", ["html content"], edit_text(PUB / "races" / "2026-23-abu-dhabi" / "index.html", "1:24.544", "1:24.999", 1))
        scenario("historical winner relationship corruption", ["html content"], edit_text(PUB / "drivers" / "max-verstappen" / "index.html", 'href="/races/2026-23-abu-dhabi/"', 'href="/races/2026-22-qatar/"', 1))
        def corrupt_search(data):
            hit = next((e for e in data if isinstance(e, dict) and e.get("title") == "Max Verstappen" and e.get("kind") == "driver"), None)
            if hit is None:
                raise AssertionError("Max Verstappen search entry not found")
            hit["url"] = "/drivers/max-defect/"
            hit["subtitle"] = "Netherlands · 0 titles · 0 wins"
        scenario("search entry corruption", ["search"], mutate_json(PUB / "search" / "index.json", corrupt_search))
        scenario("sitemap entry corruption", ["sitemap"], edit_text(PUB / "sitemap.xml", "/drivers/max-verstappen/", "/drivers/max-defect/", 1))
        def delete_ctx(backup):
            path = CTX / "drivers__max-verstappen__.json"
            backup(path)
            path.unlink()
        scenario("missing generated context", ["missing contexts"], delete_ctx)
        def corrupt_ctx(data):
            data["results"][0]["points"] = 99
            data["results"][0]["time"] = "1:27:36.999"
        scenario("context race result corruption", ["context data"], mutate_json(CTX / "races__2026-23-abu-dhabi__.json", corrupt_ctx))
        final_rc, final_rep = run_verify(cache=cache)
        if final_rc != 0 or not final_rep.get("ok"):
            failures.append("final baseline verification")
    finally:
        Path(cache).unlink(missing_ok=True)
    rep = {"ok": not failures, "scenarios": results, "failures": failures,
           "seconds": round(time.perf_counter() - t0, 3), "baseline_ok": base_rep.get("ok", False),
           "final_baseline_ok": final_rep.get("ok", False) if "final_rep" in locals() else False}
    (ROOT / "verification").mkdir(exist_ok=True)
    (ROOT / "verification" / "negative-controls.json").write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps(rep, indent=2))
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
