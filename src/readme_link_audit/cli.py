"""Check links in Markdown documentation with no runtime dependencies."""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path


INLINE_LINK = re.compile(r"!?\[[^\]]*\]\(\s*(?:<([^>]+)>|([^\s)]+))(?:\s+[^)]*)?\)")
REFERENCE_DEFINITION = re.compile(r"^\s{0,3}\[([^\]]+)\]:\s*(?:<([^>]+)>|(\S+))", re.MULTILINE)
REFERENCE_LINK = re.compile(r"!?\[([^\]]+)\]\[([^\]]*)\]")
HTML_LINK = re.compile(r"\b(?:href|src)\s*=\s*([\"'])(.*?)\1", re.IGNORECASE)
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
INLINE_CODE = re.compile(r"(`+)(.*?)\1")


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    target: str
    reason: str


def _visible_lines(content: str):
    """Yield lines with fenced and inline code removed."""
    fence_char = None
    fence_width = 0
    for number, line in enumerate(content.splitlines(), 1):
        marker = FENCE.match(line)
        if marker:
            token = marker.group(1)
            if fence_char is None:
                fence_char, fence_width = token[0], len(token)
            elif token[0] == fence_char and len(token) >= fence_width:
                fence_char = None
            continue
        if fence_char is None:
            yield number, INLINE_CODE.sub("", line)


def _slug(value: str) -> str:
    value = re.sub(r"<[^>]*>", "", value).lower().strip()
    value = re.sub(r"[^\w\- ]", "", value, flags=re.UNICODE)
    return re.sub(r"\s+", "-", value)


def _anchors(content: str) -> set[str]:
    anchors: set[str] = set()
    counts: dict[str, int] = {}
    for _, line in _visible_lines(content):
        heading = HEADING.match(line)
        if not heading:
            continue
        base = _slug(heading.group(1))
        number = counts.get(base, 0)
        anchors.add(f"{base}-{number}" if number else base)
        counts[base] = number + 1
    return anchors


def _extract(content: str):
    visible = list(_visible_lines(content))
    definitions: dict[str, str] = {}
    for _, line in visible:
        for match in REFERENCE_DEFINITION.finditer(line):
            definitions[match.group(1).strip().casefold()] = match.group(2) or match.group(3)
    for number, line in visible:
        if REFERENCE_DEFINITION.match(line):
            continue
        for match in INLINE_LINK.finditer(line):
            yield number, match.group(1) or match.group(2)
        for match in REFERENCE_LINK.finditer(line):
            key = (match.group(2) or match.group(1)).strip().casefold()
            if key in definitions:
                yield number, definitions[key]
            else:
                yield number, f"[missing reference: {key}]"
        for match in HTML_LINK.finditer(line):
            yield number, match.group(2)


def _web_status(url: str, timeout: float) -> str | None:
    headers = {"User-Agent": "readme-link-audit/0.1 (+documentation link check)"}
    for method in ("HEAD", "GET"):
        try:
            request = urllib.request.Request(url, headers=headers, method=method)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return None if response.status < 400 else f"HTTP {response.status}"
        except urllib.error.HTTPError as exc:
            if method == "HEAD" and exc.code in (403, 405):
                continue
            return f"HTTP {exc.code}"
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            return f"request failed: {exc}"
    return "request failed"


def audit(path: Path, *, online: bool = False, timeout: float = 5.0) -> tuple[int, list[Finding]]:
    """Return checked target count and findings for one file or a Markdown tree."""
    path = path.resolve()
    if not path.exists():
        raise FileNotFoundError(path)
    files = [path] if path.is_file() else sorted(
        file for file in path.rglob("*.md")
        if not any(part in {".git", ".venv", "node_modules"} for part in file.relative_to(path).parts)
    )
    if path.is_file() and path.suffix.lower() != ".md":
        raise ValueError("The input file must have a .md extension")
    findings: list[Finding] = []
    checked = 0
    web_cache: dict[str, str | None] = {}
    anchor_cache: dict[Path, set[str]] = {}
    for file in files:
        content = file.read_text(encoding="utf-8")
        for line, target in _extract(content):
            checked += 1
            reason = None
            if target.startswith("[missing reference:"):
                reason = "reference definition is missing"
            else:
                parsed = urllib.parse.urlsplit(target)
                if parsed.scheme in ("http", "https"):
                    if online:
                        if target not in web_cache:
                            web_cache[target] = _web_status(target, timeout)
                        reason = web_cache[target]
                elif parsed.scheme or target.startswith("//"):
                    pass  # mailto:, tel:, and other non-file links are outside this audit.
                else:
                    relative = urllib.parse.unquote(parsed.path)
                    destination = (file.parent / relative).resolve() if relative else file
                    if not destination.exists():
                        reason = "local file does not exist"
                    elif parsed.fragment and destination.suffix.lower() == ".md":
                        if destination not in anchor_cache:
                            anchor_cache[destination] = _anchors(destination.read_text(encoding="utf-8"))
                        fragment = urllib.parse.unquote(parsed.fragment).lower()
                        if fragment not in anchor_cache[destination]:
                            reason = "Markdown anchor does not exist"
            if reason:
                findings.append(Finding(str(file), line, target, reason))
    return checked, findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check links in Markdown documentation")
    parser.add_argument("path", nargs="?", default=".", type=Path, help="Markdown file or directory")
    parser.add_argument("--online", action="store_true", help="Also check http(s) links")
    parser.add_argument("--timeout", type=float, default=5.0, help="Seconds per web request")
    parser.add_argument("--json", action="store_true", help="Print machine-readable results")
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    try:
        checked, findings = audit(args.path, online=args.online, timeout=args.timeout)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(2, f"error: {exc}\n")
    if args.json:
        print(json.dumps({"checked": checked, "broken": len(findings), "findings": [asdict(item) for item in findings]}, indent=2))
    else:
        for item in findings:
            print(f"{item.file}:{item.line}: {item.target} — {item.reason}")
        print(f"Checked {checked} links; {len(findings)} broken.")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())

