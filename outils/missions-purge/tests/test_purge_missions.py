#!/usr/bin/env python3
"""Tests unitaires de la logique statut / date de purge_missions.py."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import purge_missions as pm  # noqa: E402

NOW = pm.parse_datetime("2026-12-01T22:00:00+01:00")
assert NOW is not None


def mission_text(
    mission_id: str = "M-2026-01-01-001",
    status: str = "pending",
    created_at: str = "2026-01-01T10:00:00+01:00",
    extra_fm: str = "",
    body_suffix: str = "",
) -> str:
    fm = (
        "---\n"
        f"mission_id: {mission_id}\n"
        f"created_at: {created_at}\n"
        "priority: normal\n"
        f"status: {status}\n"
        "author: Butler\n"
        f"{extra_fm}"
        "---\n\n"
        "## Mission\n1. Faire quelque chose.\n\n"
        "## Paramètres\n- aucun\n\n"
        "## Sortie\n- un fichier\n\n"
        "## Rapport\n- Destinataire : Mad.\n"
        f"{body_suffix}"
    )
    return fm


class ParseHelpers(unittest.TestCase):
    def test_lock_libre(self):
        text = "lock\nmission_id=libre\ntimestamp=1796152483\n"
        info = pm.parse_lock_text(text)
        self.assertTrue(info["parseable"])
        self.assertFalse(info["held"])
        self.assertEqual(info["mission_id"], "libre")
        self.assertEqual(info["timestamp"], 1796152483)
        self.assertTrue(info["timestamp_iso"].startswith("2026-12-01T20:14:43"))

    def test_lock_held(self):
        text = "lock\nmission_id=M-2026-12-01-013\ntimestamp=1796152483\n"
        info = pm.parse_lock_text(text)
        self.assertTrue(info["parseable"])
        self.assertTrue(info["held"])
        self.assertEqual(info["mission_id"], "M-2026-12-01-013")

    def test_lock_unparseable(self):
        info = pm.parse_lock_text("??? garbled ???")
        self.assertFalse(info["parseable"])
        self.assertFalse(info["held"])

    def test_status_aliases(self):
        self.assertEqual(pm.classify_status("done"), "done")
        self.assertEqual(pm.classify_status("Accompli"), "done")
        self.assertEqual(pm.classify_status("terminé"), "done")
        self.assertEqual(pm.classify_status("failed"), "failed")
        self.assertEqual(pm.classify_status("échec"), "failed")
        self.assertEqual(pm.classify_status("Echec"), "failed")
        self.assertEqual(pm.classify_status("pending"), "other")
        self.assertEqual(pm.classify_status("in_progress"), "other")
        self.assertEqual(pm.classify_status("weird-xyz"), "unknown")
        self.assertEqual(pm.classify_status(""), "unknown")
        self.assertEqual(pm.classify_status(None), "unknown")

    def test_datetime_variants(self):
        a = pm.parse_datetime("2026-12-01T09:08:16+01:00")
        b = pm.parse_datetime("2026-12-01 09:08:16+01:00")
        c = pm.parse_datetime("2026-12-01T09:08:16+0100")
        d = pm.parse_datetime("2026-12-01T08:08:16Z")
        self.assertIsNotNone(a)
        self.assertEqual(a, b)
        self.assertEqual(a, c)
        self.assertEqual(a, d)

    def test_front_matter_and_body_date(self):
        text = mission_text(
            status="done",
            extra_fm="completed_at: 2026-10-01T12:00:00+01:00\n",
        )
        dt, src = pm.extract_completion_from_text(text)
        self.assertEqual(src, "front-matter:completed_at")
        self.assertEqual(dt, pm.parse_datetime("2026-10-01T12:00:00+01:00"))

        text2 = mission_text(status="done", body_suffix="\ncompleted_at: 2026-09-15T08:00:00+01:00\n")
        dt2, src2 = pm.extract_completion_from_text(text2)
        self.assertEqual(src2, "body:completed_at")
        self.assertEqual(dt2, pm.parse_datetime("2026-09-15T08:00:00+01:00"))


class Decisions(unittest.TestCase):
    def decide(self, name, text, modtime=None, days=30, now=NOW):
        return pm.decide_for_file(
            name=name, text=text, modtime=modtime, now=now, done_days=days
        )

    def test_done_31_days_deleted(self):
        completed = NOW - timedelta(days=31)
        text = mission_text(
            status="done",
            extra_fm="completed_at: %s\n" % completed.isoformat(),
        )
        d = self.decide("old_done.md", text)
        self.assertEqual(d["action"], "delete")
        self.assertEqual(d["completion_source"], "front-matter:completed_at")

    def test_done_10_days_kept(self):
        completed = NOW - timedelta(days=10)
        text = mission_text(
            status="done",
            extra_fm="completed_at: %s\n" % completed.isoformat(),
        )
        d = self.decide("recent_done.md", text)
        self.assertEqual(d["action"], "keep")
        self.assertEqual(d["reason"], "done_too_recent")

    def test_failed_200_days_kept(self):
        completed = NOW - timedelta(days=200)
        text = mission_text(
            status="failed",
            extra_fm="completed_at: %s\n" % completed.isoformat(),
        )
        d = self.decide("old_failed.md", text, modtime=completed)
        self.assertEqual(d["action"], "keep_failed")
        self.assertEqual(d["reason"], "failed_kept_indefinitely")

    def test_echec_alias_kept(self):
        text = mission_text(status="échec")
        d = self.decide("echec.md", text, modtime=NOW - timedelta(days=200))
        self.assertEqual(d["action"], "keep_failed")

    def test_unknown_status_skipped(self):
        text = mission_text(status="maybe")
        d = self.decide("maybe.md", text, modtime=NOW - timedelta(days=40))
        self.assertEqual(d["action"], "skip")
        self.assertEqual(d["reason"], "unknown_status")

    def test_pending_kept(self):
        text = mission_text(status="pending")
        d = self.decide("pending.md", text, modtime=NOW - timedelta(days=40))
        self.assertEqual(d["action"], "keep")
        self.assertEqual(d["reason"], "status_not_done")

    def test_in_progress_kept(self):
        text = mission_text(status="in_progress")
        d = self.decide("running.md", text, modtime=NOW - timedelta(days=40))
        self.assertEqual(d["action"], "keep")
        self.assertEqual(d["reason"], "status_not_done")

    def test_modtime_fallback_old_done(self):
        # Pas de completed_at : on utilise le mtime rclone.
        text = mission_text(status="done")
        d = self.decide(
            "done_mtime.md",
            text,
            modtime=NOW - timedelta(days=31),
        )
        self.assertEqual(d["action"], "delete")
        self.assertEqual(d["completion_source"], "rclone_modtime")

    def test_modtime_fallback_recent_done(self):
        text = mission_text(status="done")
        d = self.decide(
            "done_recent_mtime.md",
            text,
            modtime=NOW - timedelta(days=2),
        )
        self.assertEqual(d["action"], "keep")
        self.assertEqual(d["reason"], "done_too_recent")

    def test_no_status_skipped(self):
        text = "ceci n'est pas une mission\n"
        d = self.decide("notes.md", text, modtime=NOW - timedelta(days=40))
        self.assertEqual(d["action"], "skip")
        self.assertEqual(d["reason"], "no_reliable_status")

    def test_no_date_no_mtime_skipped(self):
        text = mission_text(status="done")
        d = self.decide("done_nodate.md", text, modtime=None)
        self.assertEqual(d["action"], "skip")
        self.assertEqual(d["reason"], "no_reliable_completion_date")

    def test_lock_never_deleted(self):
        d = self.decide(".lock", "lock\nmission_id=libre\n", modtime=NOW - timedelta(days=400))
        self.assertEqual(d["action"], "skip")
        self.assertEqual(d["reason"], "protected_lock")

    def test_out_file_not_mission(self):
        d = self.decide("TEST-20261201-0900.out", "cycle missions OK\n", modtime=NOW - timedelta(days=40))
        self.assertEqual(d["action"], "skip")
        self.assertEqual(d["reason"], "not_a_mission_file")

    def test_front_matter_preferred_over_modtime(self):
        text = mission_text(
            status="done",
            extra_fm="completed_at: 2026-11-25T12:00:00+01:00\n",
        )
        d = self.decide(
            "prefer_fm.md",
            text,
            modtime=NOW - timedelta(days=40),  # vieux mtime, date FM récente
        )
        self.assertEqual(d["action"], "keep")
        self.assertEqual(d["completion_source"], "front-matter:completed_at")

    def test_accompli_31_days(self):
        text = mission_text(
            status="accompli",
            extra_fm="completed_at: 2026-10-01T00:00:00+01:00\n",
        )
        d = self.decide("accompli.md", text)
        self.assertEqual(d["action"], "delete")

    def test_exact_30_days_is_eligible(self):
        completed = NOW - timedelta(days=30)
        text = mission_text(
            status="done",
            extra_fm="completed_at: %s\n" % completed.isoformat(),
        )
        d = self.decide("exact30.md", text)
        self.assertEqual(d["action"], "delete")

    def test_unparseable_explicit_date_skipped(self):
        text = mission_text(
            status="done",
            extra_fm="completed_at: pas-une-date\n",
        )
        d = self.decide("bad_date.md", text, modtime=NOW - timedelta(days=40))
        self.assertEqual(d["action"], "skip")
        self.assertEqual(d["reason"], "unparseable_completion_date")


class LocalDirRun(unittest.TestCase):
    """Intègre le CLI en mode --local-dir (pas de rclone)."""

    def run_local(self, files: dict[str, str], extras: dict[str, str] | None = None,
                  argv_extra=None):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            local = tmp_path / "missions"
            local.mkdir()
            # .lock libre par défaut
            (local / ".lock").write_text(
                "lock\nmission_id=libre\ntimestamp=1796152483\n", encoding="utf-8"
            )
            for name, content in files.items():
                (local / name).write_text(content, encoding="utf-8")
            if extras:
                for name, content in extras.items():
                    (local / name).write_text(content, encoding="utf-8")
            argv = [
                "--dry-run",
                "--local-dir", str(local),
                "--base-dir", str(tmp_path / "base"),
                "--now", "2026-12-01T22:00:00+01:00",
                "--done-days", "30",
            ]
            if argv_extra:
                argv.extend(argv_extra)
            from io import StringIO
            from contextlib import redirect_stdout, redirect_stderr
            out, err = StringIO(), StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = pm.main(argv)
            summary = json.loads(out.getvalue())
            return code, summary

    def test_mixed_local_snapshot(self):
        old = NOW - timedelta(days=31)
        recent = NOW - timedelta(days=10)
        ancient = NOW - timedelta(days=200)
        files = {
            "old_done.md": mission_text(
                "M-OLD", "done", extra_fm="completed_at: %s\n" % old.isoformat()
            ),
            "recent_done.md": mission_text(
                "M-RECENT", "done", extra_fm="completed_at: %s\n" % recent.isoformat()
            ),
            "old_failed.md": mission_text(
                "M-FAIL", "failed", extra_fm="completed_at: %s\n" % ancient.isoformat()
            ),
            "unknown.md": mission_text("M-UNK", "mysterious"),
            "pending.md": mission_text("M-PEND", "pending"),
        }
        extras = {"notes.out": "not a mission\n"}
        code, summary = self.run_local(files, extras)
        self.assertEqual(code, 0)
        self.assertTrue(summary["ok"])
        would = {item["file"] for item in summary["would_delete"]}
        self.assertEqual(would, {"old_done.md"})
        failed = {item["file"] for item in summary["kept_failed"]}
        self.assertEqual(failed, {"old_failed.md"})
        skipped_files = {item["file"] for item in summary["skipped"]}
        self.assertIn("unknown.md", skipped_files)
        self.assertIn("notes.out", skipped_files)
        self.assertIn(".lock", skipped_files)
        kept_files = {item["file"] for item in summary["kept"]}
        self.assertIn("recent_done.md", kept_files)
        self.assertIn("pending.md", kept_files)

    def test_held_lock_skips_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            local = tmp_path / "missions"
            local.mkdir()
            (local / ".lock").write_text(
                "lock\nmission_id=M-2026-12-01-013\ntimestamp=1796152483\n",
                encoding="utf-8",
            )
            (local / "old_done.md").write_text(
                mission_text(
                    "M-OLD",
                    "done",
                    extra_fm="completed_at: 2026-01-01T00:00:00+01:00\n",
                ),
                encoding="utf-8",
            )
            argv = [
                "--apply",
                "--local-dir", str(local),
                "--base-dir", str(tmp_path / "base"),
                "--now", "2026-12-01T22:00:00+01:00",
            ]
            from io import StringIO
            from contextlib import redirect_stdout, redirect_stderr
            out = StringIO()
            with redirect_stdout(out), redirect_stderr(StringIO()):
                code = pm.main(argv)
            summary = json.loads(out.getvalue())
            self.assertEqual(code, 0)
            self.assertEqual(summary["skipped_run"], "lock_held")
            self.assertEqual(summary["deleted"], [])
            # Le fichier local n'a pas été touché (pas de rclone, et run ignoré).
            self.assertTrue((local / "old_done.md").is_file())


if __name__ == "__main__":
    unittest.main()
