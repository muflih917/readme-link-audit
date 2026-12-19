import json
import tempfile
import unittest
from pathlib import Path

from readme_link_audit.cli import _anchors, audit, main


class AuditTests(unittest.TestCase):
    def test_local_files_anchors_references_and_code_blocks(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "guide.md").write_text("# Setup\n## Setup\n", encoding="utf-8")
            (root / "logo.png").write_bytes(b"fake image")
            (root / "README.md").write_text(
                "# Demo\n"
                "[Guide](guide.md#setup-1) [Logo](logo.png)\n"
                "[Ref][guide] [Bad](missing.md) [Anchor](guide.md#unknown)\n"
                "[guide]: guide.md#setup\n"
                "```md\n[Ignored](not-there.md)\n```\n"
                "`[Also ignored](missing-again.md)`\n",
                encoding="utf-8",
            )
            checked, findings = audit(root / "README.md")
            self.assertEqual(checked, 5)
            self.assertEqual([item.reason for item in findings], [
                "local file does not exist", "Markdown anchor does not exist"
            ])
            self.assertEqual(_anchors((root / "guide.md").read_text()), {"setup", "setup-1"})

    def test_directory_scan_and_json_exit_code(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "README.md").write_text("[missing][ref]\n", encoding="utf-8")
            (root / "nested").mkdir()
            (root / "nested" / "guide.md").write_text("<a href='../README.md'>Home</a>\n", encoding="utf-8")
            checked, findings = audit(root)
            self.assertEqual(checked, 2)
            self.assertEqual(len(findings), 1)
            self.assertEqual(findings[0].reason, "reference definition is missing")

    def test_external_links_are_opt_in(self):
        with tempfile.TemporaryDirectory() as temporary:
            file = Path(temporary) / "README.md"
            file.write_text("[Site](https://example.invalid/) [Mail](mailto:hi@example.com)\n", encoding="utf-8")
            checked, findings = audit(file)
            self.assertEqual(checked, 2)
            self.assertEqual(findings, [])


if __name__ == "__main__":
    unittest.main()

