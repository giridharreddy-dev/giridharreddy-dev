"""Unit tests for scripts/check_readme.py."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from scripts.check_readme import validate_readme

REPO_ROOT = Path(__file__).resolve().parent.parent


class CheckReadmeTests(unittest.TestCase):
    """Verify README structure, Markdown tables, links, and accessibility checks."""

    def _validate_content(self, content: str, extra_files: dict[str, str] | None = None) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_bytes(content.encode("utf-8"))
            if extra_files:
                for rel_path, file_content in extra_files.items():
                    target = root / rel_path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text(file_content, encoding="utf-8")
            return validate_readme(root)

    def test_repository_readme_is_valid(self) -> None:
        errors = validate_readme(REPO_ROOT)
        self.assertEqual(errors, [])

    def test_rejects_skipped_heading_level_and_multiple_h1(self) -> None:
        content = "# Title\n\n### Skipped\n\n# Second H1\n"
        errors = self._validate_content(content)
        self.assertTrue(any("skips level" in e for e in errors))
        self.assertTrue(any("Expected exactly 1 H1" in e for e in errors))

    def test_rejects_unclosed_code_fence(self) -> None:
        content = "# Title\n\n```python\nprint('hi')\n"
        errors = self._validate_content(content)
        self.assertTrue(any("unclosed fenced code block" in e for e in errors))

    def test_rejects_malformed_table_columns(self) -> None:
        content = (
            "# Title\n\n"
            "| A | B |\n"
            "| --- | --- |\n"
            "| only-one |\n"
        )
        errors = self._validate_content(content)
        self.assertTrue(any("table row column count" in e for e in errors))

    def test_validates_internal_anchors_and_relative_links(self) -> None:
        valid = (
            "# Profile\n\n"
            "## Current focus\n\n"
            "Jump to [Current focus section](#current-focus) or [Check script](scripts/check.py).\n"
        )
        self.assertEqual(
            self._validate_content(valid, {"scripts/check.py": "print('ok')\n"}),
            [],
        )

        broken = (
            "# Profile\n\n"
            "See [Missing section](#does-not-exist) and [Missing file](docs/nope.md).\n"
        )
        errors = self._validate_content(broken)
        self.assertTrue(any("#does-not-exist" in e for e in errors))
        self.assertTrue(any("docs/nope.md" in e for e in errors))

    def test_rejects_insecure_generic_and_trailing_fragment_links(self) -> None:
        content = (
            "# Profile\n\n"
            "Visit [here](http://github.com/giridharreddy-dev#) and "
            "[Trailing](#).\n"
        )
        errors = self._validate_content(content)
        self.assertTrue(any("non-descriptive link text" in e for e in errors))
        self.assertTrue(any("insecure 'http://' URL" in e for e in errors))
        self.assertTrue(any("trailing empty '#' fragment" in e for e in errors))
        self.assertTrue(any("empty internal anchor" in e for e in errors))

    def test_rejects_trailing_whitespace_and_duplicate_urls(self) -> None:
        content = (
            "# Profile\n\n"
            "Trailing line   \n"
            "[First project](https://github.com/giridharreddy-dev/algotrace)\n"
            "[Second mention](https://github.com/giridharreddy-dev/algotrace)\n"
        )
        errors = self._validate_content(content)
        self.assertTrue(any("trailing whitespace" in e for e in errors))
        self.assertTrue(any("duplicate URL" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
