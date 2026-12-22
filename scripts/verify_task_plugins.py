#!/usr/bin/env python3
"""Audit and verify Tasks and TaskNotes plugin configuration and invariant health.

Use after upgrading the Tasks or TaskNotes plugins, or during task-system audits.
Verifies:
1. TaskNotes custom userFields ('actualStart' date field) and modal configuration.
2. TaskNotes sub-day suppression (time-estimate disabled, pomodoro in status bar disabled).
3. TaskNotes excludedFolders boundary (Pantry, Archive, TV, Knowledge, Personal).
4. tasknotes-clean.css presence, activation, and Pomodoro hiding rules.
5. Obsidian Tasks plugin customStatuses ([$], [>], [?], [!], [/], [-]).
6. Tasks query blocks syntax integrity in 待办事项/任务视图.md.
"""

from __future__ import annotations

import json
import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plugin_data_redaction import load_plugin_data  # noqa: E402

VAULT = Path(__file__).resolve().parents[2]
TN_DIR = VAULT / ".obsidian/plugins/tasknotes"
TASKS_DIR = VAULT / ".obsidian/plugins/obsidian-tasks-plugin"
APP_JSON = VAULT / ".obsidian/appearance.json"
SNIPPET_FILE = VAULT / ".obsidian/snippets/tasknotes-clean.css"
TASK_VIEW_FILE = VAULT / "待办事项/任务视图.md"

REQUIRED_EXCLUDED_FOLDERS = [
    "Logistics/库存",
    "Archive",
    "看电视",
    "知识库",
    "个人整理",
]

EXPECTED_CUSTOM_STATUSES = {
    "$": "NON_TASK",
    ">": "NON_TASK",
    "?": "TODO",
    "!": "TODO",
    "/": "IN_PROGRESS",
    "-": "CANCELLED",
}


def audit_tasknotes() -> list[tuple[str, bool, str]]:
    results: list[tuple[str, bool, str]] = []
    manifest_path = TN_DIR / "manifest.json"
    data_path = TN_DIR / "data.json"

    if not manifest_path.exists() or not data_path.exists():
        results.append(("TaskNotes plugin installed", False, "Plugin directory or manifest missing"))
        return results

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        version = manifest.get("version", "unknown")
        results.append(("TaskNotes plugin version", True, f"v{version}"))
    except Exception as e:
        results.append(("TaskNotes manifest readable", False, str(e)))

    try:
        data = load_plugin_data(data_path)
    except Exception as e:
        results.append(("TaskNotes data.json readable", False, str(e)))
        return results

    # 1. userFields actualStart
    user_fields = data.get("userFields", [])
    has_actual_start = any(
        isinstance(f, dict) and f.get("key") == "actualStart" and f.get("type") == "date"
        for f in user_fields
    )
    results.append((
        "TaskNotes actualStart userField",
        has_actual_start,
        "Registered (key: actualStart, type: date)" if has_actual_start else "MISSING actualStart date field",
    ))

    # 2. modalFieldsConfig actual-start
    modal_fields = data.get("modalFieldsConfig", {}).get("fields", [])
    actual_modal = next((f for f in modal_fields if isinstance(f, dict) and f.get("id") == "actual-start"), None)
    is_modal_enabled = actual_modal is not None and actual_modal.get("enabled", False)
    results.append((
        "TaskNotes actual-start modal field",
        is_modal_enabled,
        "Present & enabled in modal" if is_modal_enabled else "MISSING or disabled in modalFieldsConfig",
    ))

    # 3. time-estimate disabled
    time_est = next((f for f in modal_fields if isinstance(f, dict) and f.get("id") == "time-estimate"), None)
    is_time_disabled = time_est is not None and not time_est.get("enabled", True)
    results.append((
        "TaskNotes time-estimate disabled",
        is_time_disabled,
        "Disabled in modal (pure day-level)" if is_time_disabled else "ENABLED (drift: sub-day estimate active)",
    ))

    # 4. Pomodoro in status bar disabled
    pomodoro_off = data.get("showPomodoroInStatusBar") is False
    results.append((
        "TaskNotes pomodoro status bar disabled",
        pomodoro_off,
        "Disabled (pure day-level)" if pomodoro_off else "ENABLED (drift: pomodoro active in status bar)",
    ))
    results.append((
        "TaskNotes tracked status bar disabled",
        data.get("showTrackedTasksInStatusBar") is False,
        "Expected explicit showTrackedTasksInStatusBar=false",
    ))

    # 5. excludedFolders boundary
    excluded_raw = data.get("excludedFolders", "")
    excluded_list = [f.strip() for f in excluded_raw.split(",") if f.strip()]
    missing_exclusions = [f for f in REQUIRED_EXCLUDED_FOLDERS if f not in excluded_list]
    results.append((
        "TaskNotes excludedFolders boundaries",
        len(missing_exclusions) == 0,
        f"Protected folders excluded: {', '.join(excluded_list)}"
        if not missing_exclusions
        else f"MISSING exclusions: {', '.join(missing_exclusions)}",
    ))

    # 6. CSS snippet active
    snippet_exists = SNIPPET_FILE.exists()
    snippet_enabled = False
    if APP_JSON.exists():
        try:
            app_cfg = json.loads(APP_JSON.read_text(encoding="utf-8"))
            snippet_enabled = "tasknotes-clean" in app_cfg.get("enabledCssSnippets", [])
        except Exception:
            pass

    results.append((
        "tasknotes-clean.css snippet installed",
        snippet_exists,
        "File exists under .obsidian/snippets/" if snippet_exists else "MISSING file",
    ))
    results.append((
        "tasknotes-clean.css snippet activated",
        snippet_enabled,
        "Enabled in appearance.json" if snippet_enabled else "DISABLED in appearance.json",
    ))

    # Static regression guard only; live DOM visibility still needs UI verification.
    css = SNIPPET_FILE.read_text(encoding="utf-8") if snippet_exists else ""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.DOTALL)
    hidden_selectors = {
        selector.strip()
        for selectors, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
        if re.search(r"\bdisplay\s*:\s*none\s*!important\s*(?:;|$)", declarations)
        for selector in selectors.split(",")
    }
    required_selectors = {
        '.tasknotes-status-bar.tasknotes-pomodoro-status',
        '.workspace-ribbon.mod-primary [aria-label*="pomodoro" i]',
        '.workspace-ribbon.mod-primary [aria-label*="番茄"]',
        '.date-time-picker-modal__time-field',
        '.date-time-picker-modal__time-input',
        '.tn-task-modal__time-estimate',
        '[data-field-id="time-estimate"]',
        '.tasknotes-plugin .task-card__metadata-property--totalTrackedTime',
        '.tasknotes-plugin .task-card__metadata-property--timeEstimate',
        '.tasknotes-plugin [data-event-type="timeEntry"]',
    }
    missing_selectors = sorted(required_selectors - hidden_selectors)
    results.append((
        "TaskNotes CSS hiding guards",
        not missing_selectors,
        "Status, ribbon, modal & card rules present (static only)"
        if not missing_selectors
        else f"MISSING hiding rules: {', '.join(missing_selectors)}",
    ))

    return results


def audit_tasks_plugin() -> list[tuple[str, bool, str]]:
    results: list[tuple[str, bool, str]] = []
    manifest_path = TASKS_DIR / "manifest.json"
    data_path = TASKS_DIR / "data.json"

    if not manifest_path.exists() or not data_path.exists():
        results.append(("Tasks plugin installed", False, "Plugin directory or manifest missing"))
        return results

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        version = manifest.get("version", "unknown")
        results.append(("Tasks plugin version", True, f"v{version}"))
    except Exception as e:
        results.append(("Tasks manifest readable", False, str(e)))

    try:
        data = load_plugin_data(data_path)
    except Exception as e:
        results.append(("Tasks data.json readable", False, str(e)))
        return results

    # customStatuses
    custom_statuses = data.get("statusSettings", {}).get("customStatuses", [])
    found_statuses = {
        s.get("symbol"): s.get("type")
        for s in custom_statuses
        if isinstance(s, dict)
    }

    missing_statuses = []
    for sym, exp_type in EXPECTED_CUSTOM_STATUSES.items():
        if sym not in found_statuses:
            missing_statuses.append(f"[{sym}] missing")
        elif found_statuses[sym] != exp_type:
            missing_statuses.append(f"[{sym}] type {found_statuses[sym]} != {exp_type}")

    results.append((
        "Tasks custom statuses intact",
        len(missing_statuses) == 0,
        f"All 6 custom statuses present ({', '.join(sorted(found_statuses.keys()))})"
        if not missing_statuses
        else f"Status drift: {', '.join(missing_statuses)}",
    ))

    # Query blocks in 待办事项/任务视图.md
    if TASK_VIEW_FILE.exists():
        content = TASK_VIEW_FILE.read_text(encoding="utf-8")
        query_blocks = re.findall(r"```tasks\s*\n(.*?)\n```", content, re.DOTALL)
        results.append((
            "Tasks query blocks in 任务视图.md",
            len(query_blocks) > 0,
            f"Found {len(query_blocks)} tasks query blocks" if query_blocks else "No query blocks found",
        ))
    else:
        results.append(("待办事项/任务视图.md exists", False, "File not found"))

    return results


LIVE_SURFACES = ("ribbon", "status", "date-picker", "task-modal", "task-cards")


def audit_live(surfaces: list[str]) -> list[dict]:
    """Read mounted DOM via Obsidian CLI; missing surfaces are NOT a pass."""
    probe = Path(__file__).with_name("verify_tasknotes_dom.js").read_text(encoding="utf-8")
    code = probe.replace("__SURFACES__", json.dumps(surfaces))
    try:
        result = subprocess.run(
            ["obsidian", "eval", f"vault={VAULT.name}", f"code={code}"],
            capture_output=True, text=True, timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return [{"surface": "connection", "state": "UNVERIFIED",
                 "detail": "CLI unavailable/timed out; check vault and sandbox/local IPC permissions."}]
    for line in result.stdout.splitlines():
        try:
            payload = json.loads(line.removeprefix("=> "))
        except json.JSONDecodeError:
            continue
        if not isinstance(payload, dict) or payload.get("probe") != "tasknotes-css-v1":
            continue
        rows = payload.get("results")
        if (result.returncode == 0 and isinstance(rows, list)
                and len(rows) == len(surfaces)
                and all(isinstance(r, dict) and r.get("surface") == s
                        and r.get("state") in {"PASS", "FAIL", "UNVERIFIED"}
                        for s, r in zip(surfaces, rows))):
            return rows
    return [{"surface": "connection", "state": "UNVERIFIED",
             "detail": "No valid DOM report; check CLI output and sandbox process/IPC access before assuming Obsidian is closed."}]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--static-only", action="store_true",
                        help="Configuration/CSS rules only; does NOT verify UI compatibility")
    parser.add_argument("--surface", action="append", choices=LIVE_SURFACES,
                        help="Inspect a mounted surface; repeat for several (default: all)")
    args = parser.parse_args()
    if args.static_only and args.surface:
        parser.error("--static-only cannot be combined with --surface")
    print("=" * 68)
    print("  Obsidian Tasks & TaskNotes Invariant & Configuration Audit")
    print("=" * 68)

    all_passed = True
    print("\n--- TaskNotes Plugin (Option A: Pure TaskNotes + Pure Day Dates) ---")
    for name, ok, detail in audit_tasknotes():
        status = " [PASS] " if ok else "![FAIL]!"
        if not ok:
            all_passed = False
        print(f"{status} {name:<40} : {detail}")

    print("\n--- Obsidian Tasks Plugin (Inline Protected Sync Pools & Statuses) ---")
    for name, ok, detail in audit_tasks_plugin():
        status = " [PASS] " if ok else "![FAIL]!"
        if not ok:
            all_passed = False
        print(f"{status} {name:<40} : {detail}")

    live_results = [] if args.static_only else audit_live(list(dict.fromkeys(args.surface or LIVE_SURFACES)))
    print("\n--- UI compatibility ---")
    if args.static_only:
        print("[UNVERIFIED] Static-only mode: no DOM or visual compatibility verified.")
    for row in live_results:
        print(f"[{row['state']}] {row['surface']}: {row.get('detail', '')}")
    print("\n" + "=" * 68)
    if any(r["state"] == "FAIL" for r in live_results):
        all_passed = False
    if all_passed:
        if args.static_only:
            print("  Static configuration checks passed; UI compatibility NOT verified.")
            return 0
        if any(r["state"] == "UNVERIFIED" for r in live_results):
            print("  Static checks passed; UI verification INCOMPLETE (exit 2).")
            return 2
        print("  Static checks and requested DOM surfaces passed: "
              + ", ".join(args.surface or LIVE_SURFACES)
              + ". Other surfaces/visual layout are not implied.")
        print("=" * 68)
        return 0
    else:
        print("  DRIFT DETECTED: Review the failed items above.")
        print("=" * 68)
        return 1


if __name__ == "__main__":
    sys.exit(main())
