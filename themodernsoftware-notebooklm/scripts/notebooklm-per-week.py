#!/usr/bin/env python3
"""
Week-scoped NotebookLM ingestion with evidence gating + retry + fallback.

Inputs (runtime dir):
  - course.yaml
  - weeks.json
  - week-notebooks.json

Outputs:
  - updates weeks.json + week-notebooks.json in-place
  - writes a machine-readable report: manifests/notebooklm-ingest-report.json
"""

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Tuple

import yaml


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    p = subprocess.run(["sha256sum", str(path)], capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or "sha256sum failed")
    return p.stdout.split()[0]


def run(cmd: list[str], *, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {shlex.join(cmd)}\n{p.stderr}")
    return p


def extract_id(payload: Any, keys: tuple[str, ...]) -> Optional[str]:
    if isinstance(payload, dict):
        for k in keys:
            v = payload.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return None


def _extract_source_id(payload: Any) -> Optional[str]:
    # notebooklm source add --json often returns {"source": {"id": "...", ...}}
    if isinstance(payload, dict):
        src = payload.get("source")
        if isinstance(src, dict):
            sid = src.get("id")
            if isinstance(sid, str) and sid.strip():
                return sid.strip()
    return extract_id(payload, ("source_id", "id", "uuid"))


def notebooklm_json(cmd: list[str]) -> Any:
    p = run(cmd)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or f"notebooklm failed: {shlex.join(cmd)}")
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"notebooklm returned non-JSON output for: {shlex.join(cmd)}\n{e}\n{p.stdout[:500]}")


def parse_drive_file_id(url: str) -> Optional[str]:
    m = re.search(r"drive\.google\.com/file/d/([^/]+)/", url)
    if m:
        return m.group(1)
    m = re.search(r"[?&]id=([^&]+)", url)
    if m and "drive.google.com" in url:
        return m.group(1)
    return None


def safe_filename(s: str) -> str:
    s = re.sub(r"[^\w.-]+", "_", s.strip())
    return s[:180] if len(s) > 180 else s


@dataclass
class Config:
    strict: bool
    max_attempts: int
    backoff_seconds: list[int]
    source_wait_timeout: int
    downloads_dir: Path


def load_config(course_yaml: Path, downloads_dir: Optional[Path], max_attempts: Optional[int]) -> Config:
    cfg = yaml.safe_load(course_yaml.read_text(encoding="utf-8")) or {}
    strict = bool(((cfg.get("verification") or {}).get("strict", True)))
    retry = cfg.get("retry") or {}
    backoff = retry.get("backoff_seconds") or [5, 15, 45]
    backoff_seconds = [int(x) for x in backoff]
    max_attempts_cfg = int(retry.get("max_attempts", 3))
    max_attempts_final = int(max_attempts) if max_attempts is not None else max_attempts_cfg
    source_wait_timeout = int(((cfg.get("ingest") or {}).get("source_wait_timeout_seconds")) or 240)
    dl = downloads_dir or (course_yaml.parent / "downloads")
    return Config(
        strict=strict,
        max_attempts=max_attempts_final,
        backoff_seconds=backoff_seconds,
        source_wait_timeout=source_wait_timeout,
        downloads_dir=dl,
    )


_NOTEBOOK_TITLE_TO_ID: Optional[dict[str, str]] = None


def _list_notebooks_title_map() -> dict[str, str]:
    global _NOTEBOOK_TITLE_TO_ID
    if _NOTEBOOK_TITLE_TO_ID is not None:
        return _NOTEBOOK_TITLE_TO_ID
    payload = notebooklm_json(["notebooklm", "list", "--json"])
    items: list[Any] = []
    if isinstance(payload, dict) and isinstance(payload.get("notebooks"), list):
        items = payload["notebooks"]
    elif isinstance(payload, list):
        items = payload
    out: dict[str, str] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        title = it.get("title")
        nid = extract_id(it, ("id", "notebook_id", "uuid"))
        if isinstance(title, str) and title.strip() and nid:
            out[title.strip()] = nid
    _NOTEBOOK_TITLE_TO_ID = out
    return out


def _extract_notebook_id(created: Any) -> Optional[str]:
    # notebooklm create --json typically returns {"notebook": {"id": "...", "title": "..."}}
    if isinstance(created, dict):
        nb = created.get("notebook")
        if isinstance(nb, dict):
            nid = nb.get("id")
            if isinstance(nid, str) and nid.strip():
                return nid.strip()
    return extract_id(created, ("notebook_id", "id", "uuid"))


def ensure_week_notebook(week_id: str, title: str, week_notebooks: dict, *, dry_run: bool) -> str:
    weeks_map = week_notebooks.setdefault("weeks", {})
    nb_id = weeks_map.get(week_id)
    if isinstance(nb_id, str) and nb_id.strip():
        return nb_id.strip()
    if dry_run:
        fake = f"DRYRUN_{week_id}"
        weeks_map[week_id] = fake
        return fake

    nb_title = f"TheModernSoftware - {week_id.upper()} - {title}"

    # Avoid duplicates: if a notebook with the target title already exists, reuse it.
    existing = _list_notebooks_title_map().get(nb_title)
    if existing:
        weeks_map[week_id] = existing
        return existing

    last_err = ""
    for attempt in range(1, 4):
        try:
            created = notebooklm_json(["notebooklm", "create", nb_title, "--json"])
            nb_id2 = _extract_notebook_id(created)
            if not nb_id2:
                raise RuntimeError(f"Could not determine notebook id from create response: {created}")
            weeks_map[week_id] = nb_id2
            # Refresh cache so subsequent calls can reuse.
            global _NOTEBOOK_TITLE_TO_ID
            _NOTEBOOK_TITLE_TO_ID = None
            return nb_id2
        except Exception as e:
            last_err = str(e)
            time.sleep(2 * attempt)

    raise RuntimeError(f"notebook_create_failed: {last_err}")


def source_list_ids_and_urls(notebook_id: str) -> tuple[set[str], dict[str, str]]:
    payload = notebooklm_json(["notebooklm", "source", "list", "-n", notebook_id, "--json"])
    items: list[Any]
    if isinstance(payload, dict) and isinstance(payload.get("sources"), list):
        items = payload["sources"]
    elif isinstance(payload, list):
        items = payload
    else:
        items = []

    ids: set[str] = set()
    url_to_id: dict[str, str] = {}
    for it in items:
        if not isinstance(it, dict):
            continue
        sid = extract_id(it, ("source_id", "id", "uuid"))
        if sid:
            ids.add(sid)
        u = it.get("url") or it.get("source_url") or it.get("href")
        if isinstance(u, str) and u.strip() and sid:
            url_to_id[u.strip()] = sid
    return ids, url_to_id


def wait_source_ready(notebook_id: str, source_id: str, timeout: int) -> tuple[bool, str]:
    p = run(["notebooklm", "source", "wait", source_id, "-n", notebook_id, "--timeout", str(timeout), "--json"])
    if p.returncode == 0:
        return True, ""
    # Try to parse JSON error detail if present.
    try:
        payload = json.loads(p.stdout) if p.stdout.strip() else {}
    except json.JSONDecodeError:
        payload = {}
    err = ""
    if isinstance(payload, dict):
        v = payload.get("error") or payload.get("status") or ""
        if isinstance(v, str):
            err = v.strip()
        elif v:
            err = str(v)
    if not err:
        err = (p.stderr or p.stdout or "source wait failed").strip()
    return False, err


def add_source_url(notebook_id: str, url: str, ingest_method: str) -> str:
    cmd = ["notebooklm", "source", "add", url, "-n", notebook_id, "--json"]
    if ingest_method == "youtube":
        cmd += ["--type", "youtube"]
    elif ingest_method == "url":
        cmd += ["--type", "url"]
    payload = notebooklm_json(cmd)
    sid = _extract_source_id(payload)
    if not sid:
        raise RuntimeError(f"Could not determine source id from add response: {payload}")
    return sid


def add_source_file(notebook_id: str, path: Path, mime_type: str) -> str:
    payload = notebooklm_json(
        ["notebooklm", "source", "add", str(path), "-n", notebook_id, "--type", "file", "--mime-type", mime_type, "--json"]
    )
    sid = _extract_source_id(payload)
    if not sid:
        raise RuntimeError(f"Could not determine source id from file add response: {payload}")
    return sid


def curl_download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    p = run(["curl", "-L", "--fail", "--silent", "--show-error", "-o", str(dest), url])
    if p.returncode != 0:
        raise RuntimeError((p.stderr or "curl download failed").strip())


def verify_download(verify_file_sh: Path, path: Path) -> dict:
    p = run(["bash", str(verify_file_sh), str(path)])
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or "verify-file.sh failed")
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"verify-file.sh returned non-JSON: {e}\n{p.stdout}")


def choose_download_target(downloads_dir: Path, week_id: str, asset: dict) -> Path:
    url = (asset.get("download_url") or asset.get("url") or "").strip()
    ext = ".bin"
    if re.search(r"\.pdf(\?|$)", url, re.I):
        ext = ".pdf"
    elif re.search(r"\.pptx(\?|$)", url, re.I):
        ext = ".pptx"
    elif re.search(r"\.zip(\?|$)", url, re.I):
        ext = ".zip"
    # prefer slides -> pdf
    if asset.get("type") == "slides" and "export/pdf" in url:
        ext = ".pdf"

    base = safe_filename((asset.get("text") or "")[:80] or asset.get("type") or "asset")
    name = f"{week_id}__{base}{ext}"
    return downloads_dir / week_id / name


def ingest_one_asset(
    notebook_id: str,
    week_id: str,
    asset: dict,
    cfg: Config,
    verify_file_sh: Path,
    *,
    dry_run: bool,
    cached_url_to_id: dict[str, str],
    cached_source_ids: set[str],
) -> dict:
    asset = dict(asset)
    asset.setdefault("ingest_status", "pending")
    asset.setdefault("ingest_attempts", 0)
    asset.setdefault("ingest_method", "youtube" if asset.get("type") == "video" else "url")

    # If we can match an existing NotebookLM source by URL, use it (avoids duplicates).
    if not asset.get("source_id"):
        u = (asset.get("url") or "").strip()
        if u and u in cached_url_to_id:
            asset["source_id"] = cached_url_to_id[u]

    # If we already have a source_id, verify it's ready.
    if asset.get("source_id") and asset.get("ingest_status") in ("pending", "failed"):
        if dry_run:
            asset["ingest_status"] = "ready"
            return asset
        ok, err = wait_source_ready(notebook_id, str(asset["source_id"]), cfg.source_wait_timeout)
        if ok:
            asset["ingest_status"] = "ready"
            asset.pop("last_error", None)
            return asset
        asset["last_error"] = err

    url = (asset.get("url") or "").strip()
    download_url = (asset.get("download_url") or "").strip()
    requires_login = bool(asset.get("requires_login"))

    # Retry loop: direct URL ingest first; then fallback download+upload if available.
    for attempt in range(1, cfg.max_attempts + 1):
        asset["ingest_attempts"] = int(asset.get("ingest_attempts") or 0) + 1

        if dry_run:
            asset["ingest_status"] = "ready"
            asset["source_id"] = f"DRYRUN_SRC_{week_id}_{attempt}"
            return asset

        # Attempt direct URL/youtube ingest (even if requires_login; user may already be logged in).
        try:
            sid = add_source_url(notebook_id, url, str(asset.get("ingest_method") or "url"))
            asset["source_id"] = sid
            ok, err = wait_source_ready(notebook_id, sid, cfg.source_wait_timeout)
            if ok:
                asset["ingest_status"] = "ready"
                asset.pop("last_error", None)
                cached_source_ids.add(sid)
                cached_url_to_id[url] = sid
                return asset
            asset["last_error"] = err
        except Exception as e:
            asset["last_error"] = str(e)

        # If direct failed and it looks like a login/permission issue, optionally mark blocked.
        if requires_login and cfg.strict:
            asset["ingest_status"] = "blocked"
            asset["blocked_reason"] = "requires_login_or_permission"
            return asset

        # Fallback: download+verify+upload for slides/drive links when possible.
        if download_url:
            try:
                dest = choose_download_target(cfg.downloads_dir, week_id, asset)
                curl_download(download_url, dest)
                v = verify_download(verify_file_sh, dest)
                if not v.get("verified"):
                    asset["ingest_status"] = "blocked" if cfg.strict else "failed"
                    asset["blocked_reason"] = v.get("blocked_reason") or "unverified_download"
                    asset["last_error"] = f"Downloaded file did not verify: {asset['blocked_reason']}"
                    asset["local_path"] = str(dest)
                    asset["detected_mime"] = v.get("mime") or ""
                    asset["verified"] = False
                    return asset

                mime = v.get("mime") or "application/octet-stream"
                # If it's a PDF by magic but detected differently, prefer pdf mime.
                if str(dest).lower().endswith(".pdf"):
                    mime = "application/pdf"

                sid = add_source_file(notebook_id, dest, mime)
                asset["source_id"] = sid
                ok, err = wait_source_ready(notebook_id, sid, cfg.source_wait_timeout)
                if ok:
                    asset["ingest_status"] = "ready"
                    asset["ingest_method"] = "file"
                    asset["local_path"] = str(dest)
                    asset["detected_mime"] = v.get("mime") or ""
                    asset["verified"] = True
                    asset["sha256"] = sha256_file(dest)
                    asset.pop("last_error", None)
                    cached_source_ids.add(sid)
                    return asset
                asset["last_error"] = err
            except Exception as e:
                asset["last_error"] = str(e)

        # Backoff before next attempt.
        if attempt < cfg.max_attempts:
            backoff = cfg.backoff_seconds[min(attempt - 1, len(cfg.backoff_seconds) - 1)]
            time.sleep(backoff)

    asset["ingest_status"] = "failed"
    return asset


def pick_target_weeks(weeks_state: dict, diff: Optional[dict], explicit: Optional[list[str]]) -> list[str]:
    if explicit:
        return explicit
    if diff and isinstance(diff.get("weeks"), dict):
        touched = sorted(diff["weeks"].keys())
        if touched:
            return touched
    # default: all weeks not yet ingested/completed or previously failed
    out: list[str] = []
    for w in weeks_state.get("weeks") or []:
        if not isinstance(w, dict):
            continue
        st = w.get("status") or "discovered"
        if st in ("discovered", "failed"):
            out.append(str(w.get("week_id")))
    return sorted([x for x in out if x and x != "None"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runtime_dir", help="Runtime directory created by init-workspace.sh")
    ap.add_argument("--diff", default=None, help="weeks-diff.json path (optional)")
    ap.add_argument("--weeks", default=None, help="Comma-separated week_ids to process (optional)")
    ap.add_argument("--downloads-dir", default=None, help="Override downloads dir (default: <runtime>/downloads)")
    ap.add_argument("--max-attempts", type=int, default=None, help="Override retry.max_attempts from course.yaml")
    ap.add_argument("--dry-run", action="store_true", help="Do not call NotebookLM; mark as ready for testing")
    args = ap.parse_args()

    runtime = Path(args.runtime_dir)
    course_yaml = runtime / "course.yaml"
    weeks_json = runtime / "weeks.json"
    week_notebooks_json = runtime / "week-notebooks.json"
    manifests_dir = runtime / "manifests"
    report_path = manifests_dir / "notebooklm-ingest-report.json"
    diff_path = Path(args.diff) if args.diff else (runtime / "weeks-diff.json")

    if not course_yaml.exists() or not weeks_json.exists() or not week_notebooks_json.exists():
        print("ERROR: runtime dir missing required files: course.yaml / weeks.json / week-notebooks.json", file=sys.stderr)
        return 2

    cfg = load_config(course_yaml, Path(args.downloads_dir) if args.downloads_dir else None, args.max_attempts)
    weeks_state = load_json(weeks_json)
    week_notebooks = load_json(week_notebooks_json)
    diff = load_json(diff_path) if diff_path.exists() else None

    explicit_weeks = [w.strip() for w in (args.weeks.split(",") if args.weeks else []) if w.strip()]
    targets = pick_target_weeks(weeks_state, diff, explicit_weeks or None)

    script_dir = Path(__file__).resolve().parent
    verify_file_sh = script_dir / "verify-file.sh"
    if not verify_file_sh.exists():
        print(f"ERROR: missing verify script: {verify_file_sh}", file=sys.stderr)
        return 2

    report: dict[str, Any] = {
        "course_id": weeks_state.get("course_id", "themodernsoftware"),
        "started_at": now_iso(),
        "runtime_dir": str(runtime),
        "targets": targets,
        "weeks": {},
        "errors": [],
    }

    # Index runtime weeks by id for in-place updates.
    weeks_list = weeks_state.get("weeks") or []
    by_id: dict[str, dict] = {w.get("week_id"): w for w in weeks_list if isinstance(w, dict) and w.get("week_id")}

    for week_id in targets:
        w = by_id.get(week_id)
        if not w:
            report["errors"].append(f"week_id not found in weeks.json: {week_id}")
            continue

        title = str(w.get("title") or week_id)
        try:
            nb_id = ensure_week_notebook(week_id, title, week_notebooks, dry_run=args.dry_run)
            # Persist mapping immediately (run is resumable even if ingestion hangs later).
            save_json(week_notebooks_json, week_notebooks)
        except Exception as e:
            w["status"] = "failed"
            w["error"] = f"notebook_create_failed: {e}"
            report["weeks"][week_id] = {"status": "failed", "error": w["error"]}
            continue
        print(f"[{week_id}] notebook_id={nb_id}", flush=True)

        week_entry: dict[str, Any] = {
            "notebook_id": nb_id,
            "assets_total": len(w.get("assets") or []),
            "assets": [],
            "status": "unknown",
        }

        cached_source_ids: set[str] = set()
        cached_url_to_id: dict[str, str] = {}
        if not args.dry_run:
            try:
                cached_source_ids, cached_url_to_id = source_list_ids_and_urls(nb_id)
            except Exception as e:
                week_entry["warning"] = f"source_list_failed: {e}"

        assets_all = [a for a in (w.get("assets") or []) if isinstance(a, dict)]
        for i, asset in enumerate(assets_all):
            url = (asset.get("url") or "").strip()
            atype = asset.get("type") or ""
            st0 = asset.get("ingest_status") or "pending"
            print(f"[{week_id}] asset {i+1}/{len(assets_all)} type={atype} status={st0} url={url}", flush=True)

            if (asset.get("ingest_status") == "ready") and asset.get("source_id"):
                updated = asset
            else:
                updated = ingest_one_asset(
                    nb_id,
                    week_id,
                    asset,
                    cfg,
                    verify_file_sh,
                    dry_run=args.dry_run,
                    cached_url_to_id=cached_url_to_id,
                    cached_source_ids=cached_source_ids,
                )

            assets_all[i] = updated
            week_entry["assets"].append(
                {
                    "url": updated.get("url"),
                    "type": updated.get("type"),
                    "ingest_status": updated.get("ingest_status"),
                    "ingest_attempts": updated.get("ingest_attempts"),
                    "source_id": updated.get("source_id"),
                    "blocked_reason": updated.get("blocked_reason"),
                    "last_error": updated.get("last_error"),
                }
            )
            print(
                f"[{week_id}] -> {updated.get('ingest_status')} attempts={updated.get('ingest_attempts')} source_id={updated.get('source_id')}",
                flush=True,
            )

            # Persist per-asset progress so we can resume mid-week.
            w["assets"] = assets_all
            w["last_attempt_at"] = now_iso()
            save_json(weeks_json, weeks_state)

        # Evidence gate: ready assets must appear in source list.
        evidence_ok = True
        if cfg.strict and not args.dry_run:
            try:
                ids, _ = source_list_ids_and_urls(nb_id)
                for a in w["assets"]:
                    if a.get("ingest_status") == "ready":
                        sid = a.get("source_id")
                        if not sid or sid not in ids:
                            a["ingest_status"] = "failed"
                            a["last_error"] = "evidence_gate_failed: source_id not present in source list"
                            evidence_ok = False
            except Exception as e:
                evidence_ok = False
                w["error"] = f"evidence_gate_source_list_failed: {e}"

        statuses = [a.get("ingest_status") for a in w.get("assets") or [] if isinstance(a, dict)]
        ready_count = sum(1 for s in statuses if s == "ready")
        failed_count = sum(1 for s in statuses if s == "failed")
        pending_count = sum(1 for s in statuses if s == "pending")
        blocked_count = sum(1 for s in statuses if s == "blocked")

        if not evidence_ok:
            w["status"] = "failed"
            w["error"] = w.get("error") or "evidence_gate_failed"
            week_entry["status"] = "failed"
            week_entry["error"] = w["error"]
        elif pending_count > 0:
            w["status"] = "failed"
            w["error"] = w.get("error") or f"ingest_incomplete: ready={ready_count} blocked={blocked_count} failed={failed_count} pending={pending_count}"
            week_entry["status"] = "failed"
            week_entry["error"] = w["error"]
        elif ready_count == 0:
            w["status"] = "failed"
            w["error"] = "ingest_failed: no_ready_sources"
            week_entry["status"] = "failed"
            week_entry["error"] = w["error"]
        else:
            # Partial ingestion is allowed: asset-level failures remain visible in weeks.json.
            w["status"] = "ingested"
            w.pop("error", None)
            week_entry["status"] = "ingested"

        report["weeks"][week_id] = week_entry

        # Persist after each week to keep runs resumable.
        save_json(weeks_json, weeks_state)
        save_json(week_notebooks_json, week_notebooks)

    report["finished_at"] = now_iso()
    save_json(report_path, report)

    # Exit non-zero if any target week failed.
    any_failed = any(v.get("status") == "failed" for v in (report.get("weeks") or {}).values() if isinstance(v, dict))
    return 1 if any_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
