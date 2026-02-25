#!/usr/bin/env python3
"""
Generate per-week study outputs from a week notebook:
  - lesson plan (bilingual)
  - lecture notes (bilingual)
  - video overview script (bilingual)
  - optional: NotebookLM video artifact + download

Updates weeks.json with output paths and status progression.
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import yaml


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(cmd: list[str], *, check: bool = False) -> subprocess.CompletedProcess:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(f"Command failed ({p.returncode}): {shlex.join(cmd)}\n{p.stderr}")
    return p


def notebooklm_json(cmd: list[str]) -> Any:
    p = run(cmd)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or f"notebooklm failed: {shlex.join(cmd)}")
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"notebooklm returned non-JSON output for: {shlex.join(cmd)}\n{e}\n{p.stdout[:500]}")


def extract_id(payload: Any, keys: tuple[str, ...]) -> Optional[str]:
    if isinstance(payload, dict):
        for k in keys:
            v = payload.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()
    return None


def read_prompt(path: Path) -> str:
    s = path.read_text(encoding="utf-8").strip()
    if not s:
        raise RuntimeError(f"Empty prompt: {path}")
    return s


def ask_to_markdown(notebook_id: str, prompt: str) -> str:
    p = run(["notebooklm", "ask", "-n", notebook_id, "--new", prompt])
    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip() or "notebooklm ask failed")
    out = p.stdout.strip()
    if len(out) < 50:
        raise RuntimeError("notebooklm ask returned too-short output")
    return out + "\n"


def generate_video_artifact(notebook_id: str, description: str, *, style: str, fmt: str, language: str) -> str:
    payload = notebooklm_json(
        [
            "notebooklm",
            "generate",
            "video",
            description,
            "-n",
            notebook_id,
            "--style",
            style,
            "--format",
            fmt,
            "--language",
            language,
            "--json",
        ]
    )
    aid = extract_id(payload, ("artifact_id", "id", "uuid"))
    if not aid:
        raise RuntimeError(f"Could not determine artifact id from generate response: {payload}")
    # Ensure completed.
    w = run(["notebooklm", "artifact", "wait", aid, "-n", notebook_id, "--timeout", "600", "--json"])
    if w.returncode != 0:
        raise RuntimeError((w.stderr or w.stdout or "artifact wait failed").strip())
    return aid


def download_video_artifact(notebook_id: str, artifact_id: str, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    p = run(["notebooklm", "download", "video", "-n", notebook_id, "-a", artifact_id, str(out_path), "--force"])
    if p.returncode != 0:
        raise RuntimeError((p.stderr or "video download failed").strip())
    if not out_path.exists() or out_path.stat().st_size < 10_240:
        raise RuntimeError("downloaded video file missing or too small")


def pick_targets(weeks_state: dict, diff: Optional[dict], explicit: Optional[list[str]]) -> list[str]:
    if explicit:
        return explicit
    if diff and isinstance(diff.get("weeks"), dict):
        touched = sorted(diff["weeks"].keys())
        if touched:
            return touched
    out: list[str] = []
    for w in weeks_state.get("weeks") or []:
        if not isinstance(w, dict):
            continue
        if (w.get("status") or "") in ("ingested", "drafted", "video_pending"):
            out.append(str(w.get("week_id")))
    return sorted([x for x in out if x and x != "None"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("runtime_dir")
    ap.add_argument("--diff", default=None, help="weeks-diff.json path (optional)")
    ap.add_argument("--weeks", default=None, help="Comma-separated week_ids to process (optional)")
    ap.add_argument("--force", action="store_true", help="Regenerate even if output paths exist")
    ap.add_argument("--dry-run", action="store_true", help="Do not call NotebookLM; write placeholder outputs")
    args = ap.parse_args()

    runtime = Path(args.runtime_dir)
    course_yaml = runtime / "course.yaml"
    weeks_json = runtime / "weeks.json"
    week_notebooks_json = runtime / "week-notebooks.json"
    prompts_dir = runtime / "prompts"
    manifests_dir = runtime / "manifests"
    out_dir = runtime / "outputs"
    report_path = manifests_dir / "generate-report.json"
    diff_path = Path(args.diff) if args.diff else (runtime / "weeks-diff.json")

    if not course_yaml.exists() or not weeks_json.exists() or not week_notebooks_json.exists():
        print("ERROR: runtime dir missing required files: course.yaml / weeks.json / week-notebooks.json", file=sys.stderr)
        return 2

    cfg = yaml.safe_load(course_yaml.read_text(encoding="utf-8")) or {}
    video_cfg = ((cfg.get("outputs") or {}).get("video") or {})
    video_mode = str(video_cfg.get("mode") or "script")
    v_style = str(video_cfg.get("artifact_style") or "classic")
    v_fmt = str(video_cfg.get("artifact_format") or "explainer")
    v_lang = str(video_cfg.get("artifact_language") or "zh-Hans")
    strict = bool(((cfg.get("verification") or {}).get("strict", True)))

    lesson_prompt = read_prompt(prompts_dir / "lesson-plan.prompt.md")
    notes_prompt = read_prompt(prompts_dir / "lecture-notes.prompt.md")
    video_prompt = read_prompt(prompts_dir / "video.prompt.md")

    weeks_state = load_json(weeks_json)
    week_notebooks = load_json(week_notebooks_json)
    diff = load_json(diff_path) if diff_path.exists() else None

    explicit_weeks = [w.strip() for w in (args.weeks.split(",") if args.weeks else []) if w.strip()]
    targets = pick_targets(weeks_state, diff, explicit_weeks or None)

    report: dict[str, Any] = {
        "course_id": weeks_state.get("course_id", "themodernsoftware"),
        "started_at": now_iso(),
        "runtime_dir": str(runtime),
        "targets": targets,
        "weeks": {},
        "errors": [],
    }

    weeks_list = weeks_state.get("weeks") or []
    by_id: dict[str, dict] = {w.get("week_id"): w for w in weeks_list if isinstance(w, dict) and w.get("week_id")}
    nb_map = (week_notebooks.get("weeks") or {}) if isinstance(week_notebooks, dict) else {}

    for week_id in targets:
        w = by_id.get(week_id)
        if not w:
            report["errors"].append(f"week_id not found in weeks.json: {week_id}")
            continue
        nb_id = nb_map.get(week_id)
        if not nb_id:
            w["status"] = "failed"
            w["error"] = "missing_notebook_id_for_week"
            report["weeks"][week_id] = {"status": "failed", "error": w["error"]}
            continue

        ready_sources = [a for a in (w.get("assets") or []) if isinstance(a, dict) and a.get("ingest_status") == "ready"]
        if strict and len(ready_sources) == 0:
            w["status"] = "failed"
            w["error"] = "no_ready_sources_for_generation"
            report["weeks"][week_id] = {"status": "failed", "error": w["error"]}
            continue

        week_out = out_dir / week_id
        week_out.mkdir(parents=True, exist_ok=True)

        lesson_path = week_out / "lesson-plan.zh-en.md"
        notes_path = week_out / "lecture-notes.zh-en.md"
        video_script_path = week_out / "video-script.zh-en.md"
        video_file_path = week_out / "video-overview.mp4"

        try:
            if args.dry_run:
                lesson_path.write_text(f"# {week_id} lesson plan (dry-run)\n", encoding="utf-8")
                notes_path.write_text(f"# {week_id} lecture notes (dry-run)\n", encoding="utf-8")
                video_script_path.write_text(f"# {week_id} video script (dry-run)\n", encoding="utf-8")
            else:
                if args.force or not lesson_path.exists():
                    lesson_path.write_text(ask_to_markdown(nb_id, lesson_prompt), encoding="utf-8")
                if args.force or not notes_path.exists():
                    notes_path.write_text(ask_to_markdown(nb_id, notes_prompt), encoding="utf-8")
                if video_mode in ("script", "both") and (args.force or not video_script_path.exists()):
                    video_script_path.write_text(ask_to_markdown(nb_id, video_prompt), encoding="utf-8")

            w["lesson_plan_path"] = str(lesson_path)
            w["lecture_notes_path"] = str(notes_path)
            if video_mode in ("script", "both"):
                w["video_script_path"] = str(video_script_path)

            # Optional video artifact
            if video_mode in ("artifact", "both"):
                if args.dry_run:
                    w["video_artifact_id"] = f"DRYRUN_ART_{week_id}"
                    w["video_local_path"] = str(video_file_path)
                else:
                    desc = f"Bilingual Chinese-first video overview for {week_id}: {w.get('title') or ''}".strip()
                    aid = generate_video_artifact(nb_id, desc, style=v_style, fmt=v_fmt, language=v_lang)
                    w["video_artifact_id"] = aid
                    w["status"] = "video_pending"
                    save_json(weeks_json, weeks_state)
                    download_video_artifact(nb_id, aid, video_file_path)
                    w["video_local_path"] = str(video_file_path)

            # Status progression
            if video_mode in ("artifact", "both"):
                if w.get("video_local_path"):
                    w["status"] = "completed"
                else:
                    w["status"] = "video_pending"
            else:
                # script-only is considered drafted; user can add artifact mode later.
                w["status"] = "drafted"

            w.pop("error", None)
            report["weeks"][week_id] = {
                "status": w["status"],
                "notebook_id": nb_id,
                "lesson_plan_path": w.get("lesson_plan_path"),
                "lecture_notes_path": w.get("lecture_notes_path"),
                "video_script_path": w.get("video_script_path"),
                "video_artifact_id": w.get("video_artifact_id"),
                "video_local_path": w.get("video_local_path"),
            }
            w["last_attempt_at"] = now_iso()
        except Exception as e:
            w["status"] = "failed"
            w["error"] = f"generation_failed: {e}"
            report["weeks"][week_id] = {"status": "failed", "error": w["error"]}
        finally:
            save_json(weeks_json, weeks_state)

    report["finished_at"] = now_iso()
    save_json(report_path, report)
    any_failed = any(v.get("status") == "failed" for v in (report.get("weeks") or {}).values() if isinstance(v, dict))
    return 1 if any_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

