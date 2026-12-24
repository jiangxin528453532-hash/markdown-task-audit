import json
from datetime import date
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import markdown_task_audit as audit


REFERENCE = date(2030, 4, 12)
SCRIPT = Path(__file__).resolve().parents[1] / "markdown_task_audit.py"


class ParserTests(unittest.TestCase):
    def test_all_statuses_boundaries(self):
        markdown = (
            "- [ ] Early @due(2030-04-11)\n"
            "- [ ] Same day @due(2030-04-12)\n"
            "- [ ] Last upcoming @due(2030-04-19)\n"
            "- [ ] Later @due(2030-04-20)\n"
            "- [ ] Unplanned\n"
            "- [x] Completed @due(2030-03-01)\n"
            "- [ ] Impossible @due(2030-02-30)\n"
        )
        tasks = audit.scan(markdown, "notes.md", REFERENCE, 7)
        self.assertEqual([task.status for task in tasks], list(audit.STATUSES))
        self.assertEqual(list(audit.summary(tasks).values()), [1] * 7)
        self.assertEqual([task.line for task in tasks], list(range(1, 8)))

    def test_zero_day_window(self):
        tasks = audit.scan("- [ ] Tomorrow @due(2030-04-13)", "notes.md", REFERENCE, 0)
        self.assertEqual(tasks[0].status, "later")

    def test_valid_leap_day_strict_format(self):
        self.assertEqual(audit.parse_date("2032-02-29"), date(2032, 2, 29))
        for value in ("2030-02-29", "20300412", "2030-4-12", "2030-W15-5", "2030-13-01"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                audit.parse_date(value)

    def test_malformed_and_duplicate_markers(self):
        for value in (
            "@due(2030-4-12)", "@due 2030-04-12", "@due()", "@due(2030-04-12",
            "@due(2030-04-12) @due(2030-04-14)", "@due(2030-04-12) @due",
        ):
            with self.subTest(value=value):
                tasks = audit.scan("- [ ] Item " + value, "notes.md", REFERENCE, 7)
                self.assertEqual(tasks[0].status, "invalid")
                self.assertIsNotNone(tasks[0].error)

    def test_invalid_checked_task_still_invalid(self):
        task = audit.scan("- [X] Done @due(2030-13-01)", "notes.md", REFERENCE, 7)[0]
        self.assertTrue(task.checked)
        self.assertEqual(task.status, "invalid")

    def test_bullets_numbered_nested_unicode_empty(self):
        text = "- [ ] 中文\n  * [X] Done\n+ [ ]\n1. [ ] numbered\n  2) [x] nested\n"
        tasks = audit.scan(text, "notes.md", REFERENCE, 7)
        self.assertEqual(len(tasks), 5)
        self.assertEqual([t.checked for t in tasks], [False, True, False, False, True])
        self.assertEqual(tasks[0].text, "中文")
        self.assertEqual(tasks[2].text, "")

    def test_not_tasks(self):
        text = "[ ] Not a list\n- normal bullet\n- [a] Not valid\n- [ ]missing space\n> - [ ] quote"
        self.assertEqual(audit.scan(text, "notes.md", REFERENCE, 7), [])

    def test_fenced_code_skipped(self):
        text = (
            "````markdown\n"
            "- [ ] Ignore\n"
            "```\n"
            "- [ ] Still ignore\n"
            "~~~~\n"
            "- [ ] Still ignore\n"
            "````\n"
            "- [ ] Visible\n"
            "~~~python\n"
            "- [x] Also ignore\n"
            "~~~\n"
            "- [x] Visible as well\n"
        )
        self.assertEqual([t.line for t in audit.scan(text, "notes.md", REFERENCE, 7)], [8, 12])

    def test_unclosed_fence(self):
        self.assertEqual(audit.scan("~~~\n- [ ] Hidden", "notes.md", REFERENCE, 7), [])

    def test_terminal_controls_escaped(self):
        task = audit.scan("- [ ] hello\x1b[31m", "sample\x1b.md", REFERENCE, 7)[0]
        rendered = audit.render([task], REFERENCE, 7, "text")
        self.assertNotIn("\x1b", rendered)
        self.assertIn("\\x1b", rendered)

    def test_duplicate_paths_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "note.md"
            path.write_text("- [ ] example", encoding="utf-8")
            with self.assertRaises(ValueError):
                audit.scan_files([path, path], REFERENCE, 7)

    def test_empty_report(self):
        self.assertEqual(sum(audit.summary([]).values()), 0)
        self.assertIn("overdue=0", audit.render([], REFERENCE, 7, "text"))


class CLITests(unittest.TestCase):
    def run_cli(self, *arguments):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str, arguments)],
                              capture_output=True, text=True, encoding="utf-8")

    def test_json_and_read_only_multifile(self):
        with tempfile.TemporaryDirectory() as temp:
            a = Path(temp) / "first.md"
            b = Path(temp) / "second.md"
            a.write_bytes(b"\xef\xbb\xbf- [ ] First @due(2030-04-11)\r\n")
            b.write_text("2. [x] 中文", encoding="utf-8")
            before = a.read_bytes(), b.read_bytes()
            run = self.run_cli(a, b, "--today", REFERENCE.isoformat(), "--format", "json")
            self.assertEqual(run.returncode, 0, run.stderr)
            data = json.loads(run.stdout)
            self.assertEqual(data["today"], "2030-04-12")
            self.assertEqual(data["summary"]["overdue"], 1)
            self.assertEqual(data["summary"]["done"], 1)
            self.assertEqual(data["tasks"][1]["text"], "中文")
            self.assertEqual((a.read_bytes(), b.read_bytes()), before)

    def test_overdue_exit_status(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "note.md"
            path.write_text("- [ ] Late @due(2030-04-11)", encoding="utf-8")
            run = self.run_cli(path, "--today", REFERENCE.isoformat(), "--fail-overdue")
            self.assertEqual(run.returncode, 1)
            self.assertIn("overdue=1", run.stdout)

    def test_invalid_has_priority(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "note.md"
            path.write_text("- [ ] Late @due(2030-04-11)\n- [ ] Bad @due(no)", encoding="utf-8")
            run = self.run_cli(path, "--today", REFERENCE.isoformat(), "--fail-overdue", "--format", "json")
            self.assertEqual(run.returncode, 2)
            self.assertEqual(json.loads(run.stdout)["summary"]["invalid"], 1)

    def test_missing_file_or_bad_utf8_no_partial_output(self):
        with tempfile.TemporaryDirectory() as temp:
            a = Path(temp) / "valid.md"
            b = Path(temp) / "invalid.md"
            a.write_text("- [ ] okay", encoding="utf-8")
            b.write_bytes(b"\xff")
            for invalid in [Path(temp) / "missing.md", b, Path(temp)]:
                with self.subTest(invalid=invalid.name):
                    run = self.run_cli(a, invalid)
                    self.assertEqual(run.returncode, 2)
                    self.assertEqual(run.stdout, "")
                    self.assertNotIn(str(invalid), run.stderr)

    def test_leaf_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "note.md"
            link = Path(temp) / "note-link.md"
            path.write_text("- [ ] sample", encoding="utf-8")
            link.symlink_to(path)
            run = self.run_cli(link)
            self.assertEqual(run.returncode, 2)
            self.assertEqual(run.stdout, "")

    def test_bad_argument(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "note.md"
            path.write_text("- [ ] sample", encoding="utf-8")
            self.assertEqual(self.run_cli(path, "--days", "-1").returncode, 2)
            self.assertEqual(self.run_cli(path, "--today", "2030-02-29").returncode, 2)


if __name__ == "__main__":
    unittest.main()
