#!/usr/bin/env python3
"""Incremental publication and restoration workflow for the F1DB catalogue.

Uses genuine consecutive F1DB releases (default v2026.22.0 -> v2026.23.0) to
simulate a race-weekend update plus historical corrections, then restores the
original release and proves byte-exact restoration.
"""
from __future__ import annotations
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODE = "agent"
NIFT = os.environ.get("NIFT_BIN", "nift")


def run(cmd, cwd=ROOT, timeout=600):
    t = time.perf_counter()
    p = subprocess.run(cmd, cwd=cwd, text=True, capture_output=True, timeout=timeout)
    dt = round(time.perf_counter() - t, 4)
    if p.returncode:
        sys.stderr.write(p.stdout[-2000:] + "\n" + p.stderr[-2000:] + "\n")
        raise SystemExit(f"failed ({p.returncode}): {' '.join(map(str, cmd))}")
    return {"command": [str(x) for x in cmd], "seconds": dt, "stdout": p.stdout, "stderr": p.stderr}


def snapshot():
    out = {}
    pub = ROOT / "public"
    for p in sorted(pub.rglob("*")):
        if p.is_file() and p.name not in (".DS_Store",):
            rel = str(p.relative_to(pub))
            if rel.startswith("search/") and rel != "search/index.json":
                continue
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def stage(data, release, outdir, mode):
    if outdir.exists(): shutil.rmtree(outdir)
    return run([sys.executable, str(ROOT / "scripts" / "prepare.py"), "--data", str(data),
                "--release", release, "--mode", mode, "--out", str(outdir), "--staging"])


def apply_staging(stage_dir):
    changes = {"changed": [], "added": [], "removed": []}
    cur = ROOT / "generated" / "ctx"
    new = stage_dir / "ctx"
    cur_names = {p.name for p in cur.glob("*.json")}
    new_names = {p.name for p in new.glob("*.json")}
    for name in sorted(cur_names - new_names):
        (cur / name).unlink(); changes["removed"].append(name)
    for name in sorted(new_names):
        src = new / name; dst = cur / name
        data = src.read_bytes()
        if not dst.exists() or dst.read_bytes() != data:
            dst.write_bytes(data)
            changes["added" if name not in cur_names else "changed"].append(name)
    # update non-context generated metadata
    for f in ("site.json", "search-entries.json", "routes.json", "stats.json"):
        src = stage_dir / f
        if src.exists():
            dst = ROOT / "generated" / f
            if not dst.exists() or dst.read_bytes() != src.read_bytes():
                dst.write_bytes(src.read_bytes())
    return changes


def sync_tracking(stage_dir):
    old = json.loads((ROOT / ".nift" / "tracked.json").read_text())["tracked"]
    new = json.loads((stage_dir / "tracked.json").read_text())["tracked"]
    old_map = {x["name"]: x for x in old}
    new_map = {x["name"]: x for x in new}
    ops = []
    for name in sorted(set(new_map) - set(old_map)):
        t = new_map[name]
        ops.append({"op": "add", "name": name, "title": t.get("title", name), "template": t.get("template")})
        rel = "index.html" if name == "/" else name.rstrip("/") + "/index.html"
        cp = ROOT / "content" / rel
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text("<!-- Page shell only: all structured content is rendered from the prepared context. -->\n")
    for name in sorted(set(old_map) - set(new_map)):
        ops.append({"op": "remove", "name": name})
        rel = "index.html" if name == "/" else name.rstrip("/") + "/index.html"
        cp = ROOT / "content" / rel
        if cp.exists(): cp.unlink()
    changed = [n for n in old_map if n in new_map and (old_map[n].get("template") != new_map[n].get("template") or old_map[n].get("title") != new_map[n].get("title"))]
    for n in changed:
        ops.append({"op": "add", "name": n, "title": new_map[n].get("title", n), "template": new_map[n].get("template")})
    if ops:
        bp = ROOT / "generated" / "tracked-batch.jsonl"
        bp.write_text("\n".join(json.dumps(o) for o in ops) + "\n")
        res = run([NIFT, "track", "--batch", str(bp)])
    else:
        res = None
    return {"ops": len(ops), "changed": len(changed), "add": len(set(new_map) - set(old_map)),
            "remove": len(set(old_map) - set(new_map)), "result": res}


def clean_reference(data, release, mode, workdir):
    if workdir.exists(): shutil.rmtree(workdir)
    workdir.mkdir(parents=True)
    for item in ("templates", "public", ".nift", "scripts"):
        src = ROOT / item
        if item == "public":
            dst = workdir / "public"
            dst.mkdir()
            for asset in ("assets", "favicon.svg"):
                s = src / asset
                if s.is_dir(): shutil.copytree(s, dst / asset)
                elif s.exists(): shutil.copy2(s, dst / asset)
        elif item == ".nift":
            dst = workdir / ".nift"; dst.mkdir()
            shutil.copy2(src / "config.json", dst / "config.json")
            shutil.copy2(src / "tracked.json", dst / "tracked.json")
        else:
            shutil.copytree(src, workdir / item)
    prep = stage(data, release, workdir / "generated", mode)
    tracked = json.loads((workdir / "generated" / "tracked.json").read_text())["tracked"]
    for t in tracked:
        name = t["name"]
        rel = "index.html" if name == "/" else name.rstrip("/") + "/index.html"
        cp = workdir / "content" / rel
        cp.parent.mkdir(parents=True, exist_ok=True)
        cp.write_text("<!-- Page shell only: all structured content is rendered from the prepared context. -->\n")
    build = run([NIFT, "build", "--all"], cwd=workdir)
    search = run([sys.executable, str(workdir / "scripts" / "build_search.py")], cwd=workdir)
    sitemap = run([sys.executable, str(workdir / "scripts" / "build_sitemaps.py")], cwd=workdir)
    return workdir


def compare_trees(a, b):
    ai = {str(p.relative_to(a)): hashlib.sha256(p.read_bytes()).hexdigest() for p in a.rglob("*") if p.is_file() and not str(p.relative_to(a)).startswith("search/") or (p.is_file() and str(p.relative_to(a)) == "search/index.json")}
    bi = {str(p.relative_to(b)): hashlib.sha256(p.read_bytes()).hexdigest() for p in b.rglob("*") if p.is_file() and not str(p.relative_to(b)).startswith("search/") or (p.is_file() and str(p.relative_to(b)) == "search/index.json")}
    ai = {k: v for k, v in ai.items() if k == "search/index.json" or not k.startswith("search/")}
    bi = {k: v for k, v in bi.items() if k == "search/index.json" or not k.startswith("search/")}
    ai = {k: v for k, v in ai.items() if not k.startswith("search/") or k == "search/index.json"}
    bi = {k: v for k, v in bi.items() if not k.startswith("search/") or k == "search/index.json"}
    missing = sorted(set(ai) - set(bi))
    extra = sorted(set(bi) - set(ai))
    diffs = sorted(k for k in set(ai) & set(bi) if ai[k] != bi[k])
    return {"equal": not missing and not extra and not diffs, "missing": missing[:20], "extra": extra[:20],
            "diffs": diffs[:20], "files": len(ai)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["base", "apply", "restore", "cycle"])
    ap.add_argument("--data", required=True)
    ap.add_argument("--release", default="v2026.23.0")
    ap.add_argument("--base-data", default="")
    ap.add_argument("--base-release", default="v2026.22.0")
    ap.add_argument("--mode", default=MODE)
    ap.add_argument("--result", default=str(ROOT / "generated" / "incremental-report.json"))
    a = ap.parse_args()
    rep = {"mode": a.mode}
    if a.action in ("base", "cycle"):
        base_data = a.base_data or a.data
        rep["base_prepare"] = stage(base_data, a.base_release, ROOT / "generated-next", a.mode)
        rep["base_apply"] = apply_staging(ROOT / "generated-next")
        rep["base_tracking"] = sync_tracking(ROOT / "generated-next")
        rep["base_build"] = run([NIFT, "build", "--all"])
        rep["base_search"] = run([sys.executable, str(ROOT / "scripts" / "build_search.py")])
        rep["base_sitemap"] = run([sys.executable, str(ROOT / "scripts" / "build_sitemaps.py")])
        snap = snapshot()
        (ROOT / "generated" / "snapshot-base.json").write_text(json.dumps(snap))
        rep["base_files"] = len(snap)
        if a.action == "base":
            (ROOT / "generated" / "snapshot-base.json").write_text(json.dumps(snap))
            Path(a.result).write_text(json.dumps(rep, indent=2) + "\n")
            print(json.dumps({"base_files": len(snap), "base_build_s": rep["base_build"]["seconds"]}))
            return
    if a.action in ("apply", "cycle"):
        rep["stage_r23"] = stage(a.data, a.release, ROOT / "generated-next", a.mode)
        rep["prepare_seconds"] = rep["stage_r23"]["seconds"]
        rep["changes"] = apply_staging(ROOT / "generated-next")
        rep["tracking"] = sync_tracking(ROOT / "generated-next")
        rep["incremental_build"] = run([NIFT, "build"])
        rep["search"] = run([sys.executable, str(ROOT / "scripts" / "build_search.py")])
        rep["sitemap"] = run([sys.executable, str(ROOT / "scripts" / "build_sitemaps.py")])
        rep["incremental_total_s"] = round(rep["prepare_seconds"] + rep["incremental_build"]["seconds"] + rep["search"]["seconds"] + rep["sitemap"]["seconds"], 4)
        rebuild_lines = [l for l in rep["incremental_build"]["stdout"].splitlines() if "rebuilt" in l or "built" in l]
        rep["nift_output_tail"] = "\n".join(rep["incremental_build"]["stdout"].splitlines()[-6:])
        rep["changed_contexts"] = len(rep["changes"]["changed"])
        rep["added_contexts"] = len(rep["changes"]["added"])
        rep["removed_contexts"] = len(rep["changes"]["removed"])
        # clean reference comparison
        ref = clean_reference(a.data, a.release, a.mode, Path("/tmp/f1db-clean-reference"))
        rep["clean_comparison"] = compare_trees(ROOT / "public", ref / "public")
        (ROOT / "generated" / "snapshot-updated.json").write_text(json.dumps(snapshot()))
        if a.action == "cycle":
            # restore original base snapshot
            rep["restore_stage"] = stage(a.base_data or a.data, a.base_release, ROOT / "generated-next", a.mode)
            rep["restore_changes"] = apply_staging(ROOT / "generated-next")
            rep["restore_tracking"] = sync_tracking(ROOT / "generated-next")
            rep["restore_build"] = run([NIFT, "build"])
            rep["restore_search"] = run([sys.executable, str(ROOT / "scripts" / "build_search.py")])
            rep["restore_sitemap"] = run([sys.executable, str(ROOT / "scripts" / "build_sitemaps.py")])
            base_snap = json.loads((ROOT / "generated" / "snapshot-base.json").read_text())
            now = snapshot()
            diffs = sorted(k for k in set(base_snap) | set(now) if base_snap.get(k) != now.get(k))
            rep["restoration"] = {"equal": not diffs, "diffs": diffs[:20], "files": len(now)}
            rep["restore_total_s"] = round(rep["restore_stage"]["seconds"] + rep["restore_build"]["seconds"] + rep["restore_search"]["seconds"] + rep["restore_sitemap"]["seconds"], 4)
    Path(a.result).write_text(json.dumps(rep, indent=2) + "\n")
    summary = {k: rep.get(k) for k in ("prepare_seconds", "changed_contexts", "added_contexts", "removed_contexts", "incremental_total_s", "restore_total_s", "restoration")}
    summary["incremental_build_s"] = rep.get("incremental_build", {}).get("seconds")
    summary["clean_equal"] = rep.get("clean_comparison", {}).get("equal")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
