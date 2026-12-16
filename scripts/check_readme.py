"""Zero-dependency Markdown structure and link verifier for README.md."""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*#*\s*$")
FENCE_RE = re.compile(r"^\s*(```+|~~~+)")
LINK_RE = re.compile(r"(!?)\[([^\]]*)\]\(([^)]+)\)")
AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+)>")
TABLE_SEP_CELL_RE = re.compile(r"^:?-{3,}:?$")

GENERIC_LINK_TEXTS = {
    "here",
    "click here",
    "link",
    "this link",
    "read more",
    "more",
    "repo",
    "repository",
    "demo",
    "live demo",
}

PLACEHOLDER_HOSTS = {"example.com", "example.org", "example.net"}


def github_slug(heading_text: str, seen_counts: Counter[str]) -> str:
    """Compute a GitHub-compatible heading anchor slug."""
    cleaned = re.sub(r"`([^`]*)`", r"\1", heading_text.strip().lower())
    cleaned = re.sub(r"[^\w\s-]", "", cleaned)
    slug = re.sub(r"\s", "-", cleaned)
    count = seen_counts[slug]
    seen_counts[slug] += 1
    return slug if count == 0 else f"{slug}-{count}"


def split_table_cells(line: str) -> list[str]:
    """Split a Markdown table row into trimmed cell strings."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", stripped)]


def strip_inline_code(line: str) -> str:
    """Remove inline code spans so backtick examples do not trigger link checks."""
    return re.sub(r"`[^`]*`", "", line)


def validate_readme(repo_root: Path) -> list[str]:
    """Validate README.md structure, formatting, links, and anchors."""
    errors: list[str] = []
    readme_path = repo_root / "README.md"

    if not readme_path.is_file():
        return [f"Missing required file: {readme_path}"]

    try:
        raw_bytes = readme_path.read_bytes()
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [f"README.md is not valid UTF-8: {exc}"]

    if not text.strip():
        return ["README.md must not be empty."]

    if b"\r\n" in raw_bytes:
        errors.append("README.md uses CRLF line endings; normalize to LF.")

    if not text.endswith("\n"):
        errors.append("README.md must end with a trailing newline.")

    lines = text.splitlines()
    in_fence = False
    fence_char = ""
    fence_start_line = 0

    headings: list[tuple[int, int, str]] = []
    slugs: set[str] = set()
    slug_counts: Counter[str] = Counter()
    links: list[tuple[int, bool, str, str]] = []

    i = 0
    while i < len(lines):
        line_no = i + 1
        line = lines[i]

        if line.rstrip(" \t") != line:
            errors.append(f"Line {line_no}: trailing whitespace detected.")

        fence_match = FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_start_line = line_no
            elif marker[0] == fence_char:
                in_fence = False
                fence_char = ""
            i += 1
            continue

        if in_fence:
            i += 1
            continue

        heading_match = HEADING_RE.match(line)
        if heading_match:
            level = len(heading_match.group(1))
            title = heading_match.group(2).strip()
            if not title:
                errors.append(f"Line {line_no}: empty heading.")
            else:
                headings.append((line_no, level, title))
                slugs.add(github_slug(title, slug_counts))
            i += 1
            continue

        if line.lstrip().startswith("|"):
            table_start = i
            table_lines: list[tuple[int, str]] = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                table_lines.append((i + 1, lines[i]))
                i += 1
            if len(table_lines) < 2:
                errors.append(
                    f"Line {table_start + 1}: Markdown table requires header and separator rows."
                )
            else:
                header_cells = split_table_cells(table_lines[0][1])
                sep_cells = split_table_cells(table_lines[1][1])
                if len(sep_cells) != len(header_cells):
                    errors.append(
                        f"Line {table_lines[1][0]}: table separator column count "
                        f"({len(sep_cells)}) does not match header ({len(header_cells)})."
                    )
                elif not all(TABLE_SEP_CELL_RE.match(cell) for cell in sep_cells):
                    errors.append(
                        f"Line {table_lines[1][0]}: invalid Markdown table separator row."
                    )
                for row_no, row_text in table_lines[2:]:
                    row_cells = split_table_cells(row_text)
                    if len(row_cells) != len(header_cells):
                        errors.append(
                            f"Line {row_no}: table row column count ({len(row_cells)}) "
                            f"does not match header ({len(header_cells)})."
                        )
            for row_no, row_text in table_lines:
                cleaned_row = strip_inline_code(row_text)
                for match in LINK_RE.finditer(cleaned_row):
                    links.append(
                        (row_no, match.group(1) == "!", match.group(2), match.group(3))
                    )
                for match in AUTOLINK_RE.finditer(cleaned_row):
                    links.append((row_no, False, match.group(1), match.group(1)))
            continue

        cleaned_line = strip_inline_code(line)
        for match in LINK_RE.finditer(cleaned_line):
            links.append(
                (line_no, match.group(1) == "!", match.group(2), match.group(3))
            )
        for match in AUTOLINK_RE.finditer(cleaned_line):
            links.append((line_no, False, match.group(1), match.group(1)))

        i += 1

    if in_fence:
        errors.append(f"Line {fence_start_line}: unclosed fenced code block.")

    h1_headings = [h for h in headings if h[1] == 1]
    if len(h1_headings) != 1:
        errors.append(
            f"Expected exactly 1 H1 heading ('# ...'), found {len(h1_headings)}."
        )

    prev_level = 0
    for line_no, level, title in headings:
        if prev_level and level > prev_level + 1:
            errors.append(
                f"Line {line_no}: heading '{title}' skips level "
                f"(H{prev_level} -> H{level})."
            )
        prev_level = level

    seen_targets: dict[str, int] = {}
    for line_no, is_image, label, raw_target in links:
        target = raw_target.strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1].strip()
        else:
            # Support optional Markdown link title: (url "title")
            parts = target.split(maxsplit=1)
            if len(parts) == 2 and (
                (parts[1].startswith('"') and parts[1].endswith('"'))
                or (parts[1].startswith("'") and parts[1].endswith("'"))
            ):
                target = parts[0]

        if not label.strip():
            kind = "image alt text" if is_image else "link text"
            errors.append(f"Line {line_no}: empty {kind} for target '{target}'.")
        elif not is_image and label.strip().lower() in GENERIC_LINK_TEXTS:
            errors.append(
                f"Line {line_no}: non-descriptive link text '{label.strip()}'; "
                "use descriptive text for accessibility."
            )

        if not target or any(ch.isspace() for ch in target):
            errors.append(f"Line {line_no}: malformed link target '{raw_target}'.")
            continue

        if target.startswith("#"):
            anchor = target[1:]
            if not anchor:
                errors.append(f"Line {line_no}: empty internal anchor '#'.")
            elif anchor not in slugs:
                errors.append(
                    f"Line {line_no}: internal anchor '#{anchor}' does not match any heading."
                )
            continue

        parsed = urlparse(target)
        if parsed.scheme:
            if parsed.scheme == "http":
                errors.append(
                    f"Line {line_no}: insecure 'http://' URL '{target}'; use 'https://'."
                )
            elif parsed.scheme not in {"https", "mailto"}:
                errors.append(
                    f"Line {line_no}: unsupported URL scheme '{parsed.scheme}' in '{target}'."
                )
            if parsed.scheme in {"http", "https"}:
                if not parsed.netloc:
                    errors.append(f"Line {line_no}: URL missing host '{target}'.")
                elif parsed.hostname in PLACEHOLDER_HOSTS:
                    errors.append(
                        f"Line {line_no}: placeholder host '{parsed.hostname}' in '{target}'."
                    )
                if target.endswith("#"):
                    errors.append(
                        f"Line {line_no}: trailing empty '#' fragment in URL '{target}'."
                    )
            if target in seen_targets:
                errors.append(
                    f"Line {line_no}: duplicate URL '{target}' (already linked on line {seen_targets[target]})."
                )
            else:
                seen_targets[target] = line_no
            continue

        # Relative file path inside repository
        rel_path_str, _, anchor = target.partition("#")
        if target.endswith("#") and not anchor:
            errors.append(
                f"Line {line_no}: trailing empty '#' fragment in relative link '{target}'."
            )
        if rel_path_str:
            resolved = (repo_root / rel_path_str).resolve()
            root_resolved = repo_root.resolve()
            try:
                resolved.relative_to(root_resolved)
            except ValueError:
                errors.append(
                    f"Line {line_no}: relative link '{target}' escapes repository root."
                )
                continue
            if not resolved.exists():
                errors.append(
                    f"Line {line_no}: relative link target '{rel_path_str}' does not exist."
                )

    return errors


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for README validation."""
    parser = argparse.ArgumentParser(description="Validate README.md structure and links.")
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Repository root directory containing README.md",
    )
    args = parser.parse_args(argv)

    errors = validate_readme(args.root)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    print(f"README check passed for {args.root / 'README.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
