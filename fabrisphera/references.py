"""Small Markdown link reader adapted from ICM Architect (MIT, third-party/ICM-MIT.txt)."""

import re
from urllib.parse import unquote, urlsplit

# Adapted from scripts/links.py. These are inline links, not a CommonMark parser.
LINK = re.compile(r"\[[^\]]*\]\((<[^>]+>|[^)\s]+)\)")
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")


def links(markdown):
    fence = None
    for number, line in enumerate(markdown.splitlines(), 1):
        marker = FENCE.match(line)
        if marker:
            run, tail = marker.groups()
            if fence is None:
                fence = run
            elif run.startswith(fence) and not tail.strip():
                fence = None
            continue
        if fence is None:
            for match in LINK.finditer(line):
                target = match.group(1).removeprefix("<").removesuffix(">")
                parts = urlsplit(target)
                if parts.scheme in {"http", "https", "mailto"}:
                    continue
                if parts.scheme or parts.netloc:
                    raise ValueError(f"line {number}: unsafe link {target!r}")
                if parts.path:
                    yield number, unquote(parts.path, errors="strict")
