#!/usr/bin/env python3
"""Orchestrate prepare -> Nift render -> search -> sitemaps with stage timings."""
from __future__ import annotations
import argparse, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODE_DEFAULT = "faithful"


def parse_time_file(path):
    out = {}
    try:
        text = Path(path).read_text()
    except Exception:
        return out
    m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", text)
    if m: out["max_rss_mib"] = round(int(m.group(1)) / 1024.0, 3)
    m = re.search(r"Elapsed \(wall clock\) time \(h:mm:ss or m:ss\):\s*([^\n]+)", text)
    if m: out["time_elapsed"] = m.group(1).strip()
    return out


def run(cmd, stage, cwd=ROOT):
    t = time.perf_counter()
    fd, tf = tempfile.mkstemp(prefix="nift-time-", suffix=".txt")
    os.close(fd)
    use_time = Path("/usr/bin/time").exists()
    full = (["/usr/bin/time", "-v", "-o", tf] + cmd) if use_time else cmd
    p = subprocess.run(full, cwd=cwd, text=True, capture_output=True)
    elapsed = round(time.perf_counter() - t, 3)
    info = parse_time_file(tf) if use_time else {}
    try: os.unlink(tf)
    except OSError: pass
    if p.returncode:
        sys.stderr.write(p.stdout[-3000:] + "\n" + p.stderr[-3000:] + "\n")
        raise SystemExit(f"stage {stage} failed ({p.returncode}): {' '.join(cmd)}")
    rec = {"command": cmd, "seconds": elapsed, "stdout_tail": p.stdout[-600:], "stderr_tail": p.stderr[-600:]}
    rec.update(info)
    return rec


def clean_project():
    for p in (ROOT / ".nift" / "public", ROOT / ".nift" / "identity-stage1"):
        if p.exists(): shutil.rmtree(p)
    for p in (ROOT / ".nift").glob("*"):
        if p.name in ("config.json", "tracked.json", ".lock"):
            continue
        if p.is_dir(): shutil.rmtree(p)
        elif p.is_file(): p.unlink()
    for p in (ROOT / "public").glob("*.html"):
        p.unlink()
    for d in ("drivers", "constructors", "circuits", "grands-prix", "races", "seasons", "standings",
              "engines", "engine-manufacturers", "tyre-manufacturers", "records", "search"):
        p = ROOT / "public" / d
        if p.exists(): shutil.rmtree(p)
    gen = ROOT / "generated"
    if gen.exists(): shutil.rmtree(gen)
    cont = ROOT / "content"
    if cont.exists(): shutil.rmtree(cont)
    for f in ("sitemap.xml", "robots.txt"):
        q = ROOT / "public" / f
        if q.exists(): q.unlink()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cold", action="store_true")
    ap.add_argument("--clean-output", action="store_true")
    ap.add_argument("--data", default=os.environ.get("F1DB_JSON", ""))
    ap.add_argument("--release", default="v2026.23.0")
    ap.add_argument("--mode", default=MODE_DEFAULT)
    ap.add_argument("--skip-prepare", action="store_true")
    ap.add_argument("--skip-search", action="store_true")
    ap.add_argument("--skip-sitemaps", action="store_true")
    ap.add_argument("--nift", default=os.environ.get("NIFT_BIN", "nift"))
    ap.add_argument("--prep-bin", default=os.environ.get("F1DB_PREP_BIN", "bin/f1dbprep"))
    a = ap.parse_args()
    t0 = time.perf_counter()
    stages = {}
    if a.clean_output:
        clean_project()
        stages["clean"] = {"seconds": 0.0}
    prep = ROOT / a.prep_bin
    if not a.skip_prepare:
        if prep.exists() and os.access(prep, os.X_OK):
            cmd = [str(prep), "--mode", a.mode, "--release", a.release]
            if a.data: cmd += ["--data", a.data]
        else:
            cmd = [sys.executable, str(ROOT / "scripts" / "prepare.py"), "--mode", a.mode, "--release", a.release]
            if a.data: cmd += ["--data", a.data]
        stages["prepare"] = run(cmd, "prepare")
    cmd = [a.nift, "build", "--all" if a.cold else ""]
    cmd = [x for x in cmd if x]
    stages["nift"] = run(cmd, "nift")
    prep_used = (not a.skip_prepare) and prep.exists() and os.access(prep, os.X_OK)
    prep_emitted_extras = prep_used and (ROOT / "public" / "search" / "index.json").exists() and (ROOT / "public" / "sitemap.xml").exists()
    if not a.skip_search and not prep_emitted_extras:
        stages["search"] = run([sys.executable, str(ROOT / "scripts" / "build_search.py")], "search")
    elif prep_emitted_extras:
        stages["search"] = {"seconds": 0.0, "embedded_in": "prepare"}
    if not a.skip_sitemaps and not prep_emitted_extras:
        stages["sitemaps"] = run([sys.executable, str(ROOT / "scripts" / "build_sitemaps.py")], "sitemaps")
    elif prep_emitted_extras:
        stages["sitemaps"] = {"seconds": 0.0, "embedded_in": "prepare"}
    total = round(time.perf_counter() - t0, 3)
    rep = {"mode": a.mode, "release": a.release, "seconds": total,
           "stages": {k: v.get("seconds") for k, v in stages.items()},
           "stage_rss_mib": {k: v.get("max_rss_mib") for k, v in stages.items()},
           "detail": stages}
    (ROOT / "generated" / "build-report.json").write_text(json.dumps(rep, indent=2) + "\n")
    print(json.dumps({"seconds": total, "stages": rep["stages"], "stage_rss_mib": rep["stage_rss_mib"]}, indent=2))


if __name__ == "__main__":
    main()
