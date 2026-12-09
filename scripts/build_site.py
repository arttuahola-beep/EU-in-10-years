#!/usr/bin/env python3
"""Build the static EU in 10 years site from updates/*/update.md.

Python 3 standard library only. Run from anywhere:

    python3 scripts/build_site.py
"""

from __future__ import annotations

import html
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UPDATES_DIR = ROOT / "updates"

SITE_TITLE = "EU in 10 years"
TAGLINE = (
    "A weekday edition of a ten-year forecast. The vision stays "
    "until a material rewrite. bot Pufendorf, bot Popper, and bot Socrates comment."
)
VISION_WORDS_MIN = 600
VISION_WORDS_MAX = 1300
PHILOSOPHERS = ("bot Pufendorf", "bot Popper", "bot Socrates")
# Editions before this date stay without the section. From this date it is required.
SOCIETY_REQUIRED_FROM = date(2026, 10, 2)
# Editions before this date may omit vision_revised. From this date the field is required.
VISION_REVISED_REQUIRED_FROM = date(2026, 10, 5)
VISION_BANNER = "VISION REVISED"
SOCIETY_TITLE = "Society in ten points"
SOCIETY_INTRO = (
    "A compact picture of European Union society at the horizon. "
    "The ten labels stay fixed. Rewrite a line only when the vision itself "
    "has a material social change — not when the day’s news only deepens "
    "an already-named path."
)
SOCIETY_LABELS = (
    "Form of government",
    "Social trust",
    "Type of economy",
    "Freedom of speech and press",
    "Rule of law",
    "Political competition",
    "Civil society",
    "Demography and social fabric",
    "Information and surveillance",
    "Security apparatus in society",
)

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
HREF_RE = re.compile(r"""href=(['"])(.*?)\1""")


@dataclass
class Section:
    title: str
    body_md: str
    full_md: str

    @property
    def key(self) -> str:
        return self.title.strip().lower()


@dataclass
class Update:
    folder: Path
    published: date
    horizon: date
    headline: str
    summary: str
    body_md: str
    # None on editions that predate the field. Those days wrote the vision text.
    vision_revised: date | None = None
    sections: list[Section] = field(default_factory=list)

    def vision_revised_on(self) -> date:
        """Date the living vision text was last rewritten."""
        if self.vision_revised is not None:
            return self.vision_revised
        return self.published

    def revises_vision(self) -> bool:
        """True when this edition sets vision_revised to its own date."""
        return self.vision_revised is not None and self.vision_revised == self.published

    def section(self, *prefixes: str) -> Section | None:
        for section in self.sections:
            for prefix in prefixes:
                if section.key == prefix or section.key.startswith(prefix):
                    return section
        return None

    @property
    def slug_path(self) -> str:
        return f"updates/{self.published.isoformat()}/"


def fail(messages: list[str]) -> None:
    for message in messages:
        print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def add_years(day: date, years: int) -> date:
    """Return day plus `years`, using 28 February when 29 February does not exist."""
    try:
        return day.replace(year=day.year + years)
    except ValueError:
        return day.replace(year=day.year + years, day=28)


def long_date(day: date) -> str:
    return f"{day.strftime('%A')} {day.day} {day.strftime('%B %Y')}"


def short_date(day: date) -> str:
    """Day month year, without the weekday. Example: 30 September 2026."""
    return f"{day.day} {day.strftime('%B %Y')}"


def yaml_quote(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def word_count(markdown: str) -> int:
    lines: list[str] = []
    for line in markdown.splitlines():
        line = re.sub(r"^\s{0,3}#{1,6}\s+", "", line)
        line = re.sub(r"^\s*[-*]\s+", "", line)
        line = re.sub(r"^\s*\d+\.\s+", "", line)
        line = line.replace("**", "")
        lines.append(line)
    return len(" ".join(lines).split())


def parse_front_matter(text: str, path: Path) -> tuple[dict[str, str], str]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        fail([f"{path}: starts without YAML front matter"])
    meta: dict[str, str] = {}
    for index in range(1, len(lines)):
        line = lines[index]
        if line.strip() == "---":
            body = "\n".join(lines[index + 1 :]).strip()
            return meta, body + "\n"
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        key, separator, value = line.partition(":")
        if not separator:
            fail([f"{path}: front matter line is not key: value ({line!r})"])
        meta[key.strip()] = value.strip().strip('"').strip("'")
    fail([f"{path}: front matter is not closed"])
    return {}, ""


def split_sections(body: str) -> list[Section]:
    chunks = re.split(r"(?m)^(?=## )", body.strip())
    sections: list[Section] = []
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue
        if not chunk.startswith("## "):
            continue
        heading, _, rest = chunk.partition("\n")
        title = heading[3:].strip()
        sections.append(Section(title=title, body_md=rest.strip(), full_md=chunk))
    return sections


def parse_update(folder: Path) -> Update:
    path = folder / "update.md"
    meta, body = parse_front_matter(path.read_text(encoding="utf-8"), path)
    errors: list[str] = []
    for key in ("date", "horizon", "headline", "summary"):
        if not meta.get(key):
            errors.append(f"{path}: missing front matter field {key}")
    if errors:
        fail(errors)

    published_text = meta["date"]
    horizon_text = meta["horizon"]
    if not DATE_RE.match(published_text):
        errors.append(f"{path}: date must be YYYY-MM-DD")
    if not DATE_RE.match(horizon_text):
        errors.append(f"{path}: horizon must be YYYY-MM-DD")
    if folder.name != published_text:
        errors.append(
            f"{path}: date {published_text} does not match folder {folder.name}"
        )
    if errors:
        fail(errors)

    published = date.fromisoformat(published_text)
    horizon = date.fromisoformat(horizon_text)
    expected = add_years(published, 10)
    if horizon != expected:
        fail(
            [
                f"{path}: horizon must be the publication date plus 10 years "
                f"({expected.isoformat()}, found {horizon.isoformat()})"
            ]
        )

    revised_text = meta.get("vision_revised", "").strip()
    vision_revised: date | None = None
    if revised_text:
        if not DATE_RE.match(revised_text):
            errors.append(f"{path}: vision_revised must be YYYY-MM-DD")
        else:
            vision_revised = date.fromisoformat(revised_text)
            if vision_revised > published:
                errors.append(
                    f"{path}: vision_revised {vision_revised.isoformat()} "
                    f"is after the edition date {published.isoformat()}"
                )
    elif published >= VISION_REVISED_REQUIRED_FROM:
        errors.append(f"{path}: missing front matter field vision_revised")
    if errors:
        fail(errors)

    update = Update(
        folder=folder,
        published=published,
        horizon=horizon,
        headline=meta["headline"].strip(),
        summary=meta["summary"].strip(),
        body_md=body,
        vision_revised=vision_revised,
        sections=split_sections(body),
    )
    validate_update(update, path)
    return update


def society_required(published: date) -> bool:
    return published >= SOCIETY_REQUIRED_FROM


def society_labels(body: str) -> list[str]:
    labels: list[str] = []
    for item in re.findall(r"(?m)^\s*\d+\.\s+(.*\S)\s*$", body):
        match = re.match(r"\*\*(.+?)\*\*", item)
        labels.append(match.group(1).strip() if match else item.strip())
    return labels


def society_section(update: Update) -> Section | None:
    for section in update.sections:
        if section.key == SOCIETY_TITLE.lower():
            return section
    return None


def society_body(labels: list[str] | None = None) -> str:
    chosen = list(SOCIETY_LABELS) if labels is None else labels
    items = [f"{index}. **{label}** — line." for index, label in enumerate(chosen, start=1)]
    return SOCIETY_INTRO + "\n\n" + "\n".join(items) + "\n"


def society_problems(update: Update, path: Path) -> list[str]:
    """Label, count, and placement rules. Presence is required only from the cutoff."""
    errors: list[str] = []
    society = update.section(SOCIETY_TITLE.lower())
    exact = society is not None and society.key == SOCIETY_TITLE.lower()
    if society_required(update.published):
        if not exact:
            errors.append(f"{path}: missing section '{SOCIETY_TITLE}'")
        else:
            labels = society_labels(society.body_md)
            if labels != list(SOCIETY_LABELS):
                found = "; ".join(labels) if labels else "(none)"
                errors.append(
                    f"{path}: '{SOCIETY_TITLE}' must contain exactly these 10 bold labels "
                    f"in order ({'; '.join(SOCIETY_LABELS)}); found {len(labels)}: {found}"
                )
    elif exact:
        labels = society_labels(society.body_md)
        if labels != list(SOCIETY_LABELS):
            found = "; ".join(labels) if labels else "(none)"
            errors.append(
                f"{path}: '{SOCIETY_TITLE}' must contain exactly these 10 bold labels "
                f"in order ({'; '.join(SOCIETY_LABELS)}); found {len(labels)}: {found}"
            )

    order = [section.key for section in update.sections]
    society_at = next(
        (i for i, key in enumerate(order) if key == SOCIETY_TITLE.lower()), None
    )
    philosophers_at = next(
        (i for i, key in enumerate(order) if key.startswith("philosophers")), None
    )
    falsifiers_at = next(
        (i for i, key in enumerate(order) if key.startswith("falsifiers")), None
    )
    if (
        society_at is not None
        and philosophers_at is not None
        and society_at < philosophers_at
    ):
        errors.append(f"{path}: Society in ten points must follow Philosophers")
    if falsifiers_at is not None and society_at is not None and society_at < falsifiers_at:
        errors.append(f"{path}: Society in ten points must follow Falsifiers")
    if society_at is not None and society_at != len(order) - 1:
        errors.append(f"{path}: Society in ten points must be the last section")
    return errors


def validate_update(update: Update, path: Path) -> None:
    errors: list[str] = []
    changed = update.section("what changed today")
    vision = update.section("vision for")
    philosophers = update.section("philosophers")
    if changed is None:
        errors.append(f"{path}: missing section 'What changed today'")
    elif not changed.body_md.strip():
        errors.append(f"{path}: 'What changed today' is empty")
    if vision is None:
        errors.append(f"{path}: missing section 'Vision for …'")
    else:
        if str(update.horizon.year) not in vision.title:
            errors.append(
                f"{path}: vision heading {vision.title!r} should name the "
                f"horizon year {update.horizon.year}"
            )
        count = word_count(vision.full_md)
        if not VISION_WORDS_MIN <= count <= VISION_WORDS_MAX:
            errors.append(
                f"{path}: vision is {count} words; expected "
                f"{VISION_WORDS_MIN}–{VISION_WORDS_MAX}"
            )
    if philosophers is None:
        errors.append(f"{path}: missing section 'Philosophers'")
    else:
        for name in PHILOSOPHERS:
            if name not in philosophers.body_md:
                errors.append(f"{path}: philosophers section does not mention {name}")
    if changed is not None and not re.search(r"(?m)^[-*] ", changed.body_md):
        print(
            f"warning: {path}: 'What changed today' has no bullet list of deltas",
            file=sys.stderr,
        )
    errors.extend(society_problems(update, path))

    order = [section.key for section in update.sections]
    required_prefixes = ["what changed today", "vision for", "philosophers"]
    if society_required(update.published):
        required_prefixes.append(SOCIETY_TITLE.lower())
    positions = []
    for prefix in required_prefixes:
        found = next((i for i, key in enumerate(order) if key.startswith(prefix)), None)
        if found is not None:
            positions.append(found)
    if positions != sorted(positions):
        if society_required(update.published):
            errors.append(
                f"{path}: sections must run What changed today, Vision, Philosophers, "
                "optional Falsifiers, then Society in ten points"
            )
        else:
            errors.append(
                f"{path}: sections must run What changed today, Vision, Philosophers, "
                "then optional Falsifiers"
            )
    falsifiers_at = next((i for i, key in enumerate(order) if key.startswith("falsifiers")), None)
    philosophers_at = next(
        (i for i, key in enumerate(order) if key.startswith("philosophers")), None
    )
    if (
        falsifiers_at is not None
        and philosophers_at is not None
        and falsifiers_at < philosophers_at
    ):
        errors.append(f"{path}: Falsifiers should follow Philosophers")
    if errors:
        fail(errors)
    if update.published.weekday() >= 5:
        print(
            f"warning: {update.published.isoformat()} is a weekend; "
            "the series is revised on weekdays",
            file=sys.stderr,
        )


def vision_date_problems(updates: list[Update]) -> list[str]:
    """Carry-forward dates must point at a day that actually rewrote the vision."""
    errors: list[str] = []
    revision_days: set[date] = set()
    for update in sorted(updates, key=lambda item: item.published):
        path = update.folder / "update.md"
        revised = update.vision_revised
        shouts = VISION_BANNER in update.headline or VISION_BANNER in update.summary
        if revised is None:
            revision_days.add(update.published)
        elif revised == update.published:
            revision_days.add(update.published)
            if not shouts:
                print(
                    f"warning: {path}: vision_revised equals the edition date, "
                    f"but the headline and summary do not say {VISION_BANNER}",
                    file=sys.stderr,
                )
        elif revised not in revision_days:
            errors.append(
                f"{path}: vision_revised {revised.isoformat()} is not an earlier "
                "edition that rewrote the vision"
            )
        if revised is not None and revised != update.published and shouts:
            errors.append(
                f"{path}: {VISION_BANNER} belongs only on a day whose "
                "vision_revised equals the edition date"
            )
    return errors


def validate_vision_dates(updates: list[Update]) -> None:
    errors = vision_date_problems(updates)
    if errors:
        fail(errors)


def load_updates() -> list[Update]:
    if not UPDATES_DIR.is_dir():
        fail([f"no updates directory at {UPDATES_DIR}"])
    folders = sorted(
        path for path in UPDATES_DIR.iterdir() if path.is_dir() and (path / "update.md").is_file()
    )
    if not folders:
        fail(["no updates/*/update.md files found"])
    updates = [parse_update(folder) for folder in folders]
    seen: set[str] = set()
    for update in updates:
        key = update.published.isoformat()
        if key in seen:
            fail([f"duplicate update date {key}"])
        seen.add(key)
    updates.sort(key=lambda item: item.published, reverse=True)
    validate_vision_dates(updates)
    return updates


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "section"


def inline(text: str) -> str:
    parts: list[str] = []
    cursor = 0
    for match in LINK_RE.finditer(text):
        parts.append(format_plain(text[cursor : match.start()]))
        label = format_plain(match.group(1))
        url = match.group(2).strip()
        if re.match(r"^(https?:|/|\.|#)", url):
            parts.append(f'<a href="{html.escape(url, quote=True)}">{label}</a>')
        else:
            parts.append(format_plain(match.group(0)))
        cursor = match.end()
    parts.append(format_plain(text[cursor:]))
    return "".join(parts)


def format_plain(text: str) -> str:
    escaped = html.escape(text, quote=False)
    return BOLD_RE.sub(r"<strong>\1</strong>", escaped)


def is_heading(line: str) -> bool:
    return bool(re.match(r"^#{1,3} ", line))


def is_ul(line: str) -> bool:
    return bool(re.match(r"^[-*] ", line))


def is_ol(line: str) -> bool:
    return bool(re.match(r"^\d+\. ", line))


def is_quote(line: str) -> bool:
    return line.startswith(">")


def is_fence(line: str) -> bool:
    return line.startswith("```")


def md_to_html(markdown: str) -> str:
    lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    blocks: list[str] = []
    used_ids: set[str] = set()
    index = 0

    def next_id(title: str) -> str:
        base = slugify(title)
        slug = base
        number = 2
        while slug in used_ids:
            slug = f"{base}-{number}"
            number += 1
        used_ids.add(slug)
        return slug

    def blank_then(predicate) -> bool:
        probe = index
        if probe >= len(lines) or lines[probe].strip():
            return False
        while probe < len(lines) and not lines[probe].strip():
            probe += 1
        return probe < len(lines) and predicate(lines[probe])

    while index < len(lines):
        line = lines[index]
        if not line.strip():
            index += 1
            continue
        if is_fence(line):
            index += 1
            code: list[str] = []
            while index < len(lines) and not is_fence(lines[index]):
                code.append(lines[index])
                index += 1
            if index < len(lines):
                index += 1
            blocks.append(f"<pre><code>{html.escape(chr(10).join(code))}</code></pre>")
            continue
        heading = re.match(r"^(#{1,3}) (.+)$", line)
        if heading:
            level = len(heading.group(1))
            # The page already has an h1. Markdown headings step down one level
            # past the third hash, which stays an h3.
            tag = {1: "h2", 2: "h2", 3: "h3"}[level]
            title = heading.group(2).strip()
            blocks.append(
                f'<{tag} id="{next_id(title)}">{inline(title)}</{tag}>'
            )
            index += 1
            continue
        if is_quote(line):
            quoted: list[str] = []
            while index < len(lines) and (is_quote(lines[index]) or not lines[index].strip()):
                if not lines[index].strip():
                    if not blank_then(is_quote):
                        break
                    quoted.append("")
                    index += 1
                    continue
                quoted.append(re.sub(r"^>\s?", "", lines[index]))
                index += 1
            paragraph = " ".join(part.strip() for part in quoted if part.strip())
            blocks.append(f"<blockquote><p>{inline(paragraph)}</p></blockquote>")
            continue
        if is_ul(line) or is_ol(line):
            ordered = is_ol(line)
            predicate = is_ol if ordered else is_ul
            items: list[str] = []
            while index < len(lines):
                current = lines[index]
                if predicate(current):
                    item = re.sub(r"^([-*]|\d+\.)\s+", "", current).strip()
                    items.append(f"<li>{inline(item)}</li>")
                    index += 1
                    continue
                if not current.strip() and blank_then(predicate):
                    index += 1
                    continue
                break
            tag = "ol" if ordered else "ul"
            blocks.append(f"<{tag}>\n" + "\n".join(items) + f"\n</{tag}>")
            continue
        paragraph_lines = [line.strip()]
        index += 1
        while index < len(lines) and lines[index].strip() and not block_start(lines[index]):
            paragraph_lines.append(lines[index].strip())
            index += 1
        blocks.append(f"<p>{inline(' '.join(paragraph_lines))}</p>")
    return "\n".join(blocks)


def block_start(line: str) -> bool:
    return (
        is_heading(line)
        or is_ul(line)
        or is_ol(line)
        or is_quote(line)
        or is_fence(line)
    )


def indent(text: str, spaces: int) -> str:
    pad = " " * spaces
    return "\n".join(pad + line if line else "" for line in text.strip("\n").split("\n"))


def page(title: str, description: str, depth: int, main: str) -> str:
    prefix = "../" * depth
    home = f"{prefix}index.html"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title, quote=True)}</title>
  <meta name="description" content="{html.escape(description, quote=True)}">
  <meta name="theme-color" content="#f6f5f2" media="(prefers-color-scheme: light)">
  <meta name="theme-color" content="#12161b" media="(prefers-color-scheme: dark)">
  <link rel="icon" href="{prefix}favicon.svg" type="image/svg+xml">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&amp;display=swap">
  <link rel="stylesheet" href="{prefix}styles.css">
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>
  <div class="wrap">
    <header>
      <a class="site-title" href="{home}">{html.escape(SITE_TITLE)}</a>
      <p class="tagline">{html.escape(TAGLINE)}</p>
    </header>
    <main id="main">
{indent(main, 6)}
    </main>
    <footer>
      <p>A weekday edition. The horizon is the publication date plus ten years. The vision text changes only when an edition revises it.</p>
      <p>bot Pufendorf, bot Popper, and bot Socrates comment. A forecast, not a promise.</p>
    </footer>
  </div>
</body>
</html>
"""


def kicker(update: Update) -> str:
    return (
        '<p class="kicker">'
        f'<time datetime="{update.published.isoformat()}">{html.escape(long_date(update.published))}</time> '
        f'<span class="pill">Horizon {html.escape(long_date(update.horizon))}</span>'
        "</p>"
    )


def revision_heading(update: Update) -> str:
    """Lead with the one-line change. A rewrite day leads with a loud banner."""
    banner = ""
    if update.revises_vision():
        banner = f'<p class="vision-banner" role="status">{VISION_BANNER}</p>\n  '
    return (
        f"{banner}{kicker(update)}\n"
        f'  <p class="revision-name">{html.escape(update.headline)}</p>\n'
        f"  <h1>{inline(update.summary)}</h1>"
    )


def vision_revised_line(update: Update) -> str:
    revised = update.vision_revised_on()
    return (
        '<p class="vision-revised">Vision last revised: '
        f'<time datetime="{revised.isoformat()}">{html.escape(short_date(revised))}</time>'
        "</p>"
    )


def render_society(section: Section) -> str:
    return (
        '<section class="commentary society-points" aria-labelledby="society-in-ten-points">\n'
        f'  <h2 id="society-in-ten-points">{html.escape(SOCIETY_TITLE)}</h2>\n'
        '  <div class="body">\n'
        f"{indent(md_to_html(section.body_md), 4)}\n"
        "  </div>\n"
        "</section>"
    )


def render_index(update: Update) -> str:
    changed = update.section("what changed today")
    vision = update.section("vision for")
    assert changed is not None and vision is not None
    society = society_section(update)
    society_html = ""
    if society is not None:
        society_html = indent(render_society(society), 2) + "\n"
    href = update.slug_path
    main = f"""
<article>
  {revision_heading(update)}
  <section class="changed" aria-labelledby="changed-heading">
    <h2 id="changed-heading">What changed today</h2>
    <div class="body">
{indent(md_to_html(changed.body_md), 6)}
    </div>
  </section>
  {vision_revised_line(update)}
  <details class="vision-fold">
    <summary>Vision for {html.escape(long_date(update.horizon))}</summary>
    <div class="body">
      <h2 id="vision-heading">{html.escape(vision.title)}</h2>
{indent(md_to_html(vision.body_md), 6)}
    </div>
  </details>
{society_html}  <p class="more"><a href="{href}#philosophers">Philosophers and falsifiers</a></p>
  <p class="more"><a href="archive/">All editions</a></p>
</article>
"""
    description = f"{update.summary} Horizon {long_date(update.horizon)}."
    return page(SITE_TITLE, description, 0, main)


def render_update(update: Update, updates: list[Update]) -> str:
    position = next(i for i, item in enumerate(updates) if item.published == update.published)
    # updates are newest first, so the previous publication is later in the list.
    older = updates[position + 1] if position + 1 < len(updates) else None
    newer = updates[position - 1] if position > 0 else None
    pager_parts: list[str] = []
    if older is not None:
        pager_parts.append(
            f'<a href="../../{older.slug_path}">'
            '<span class="pager-dir">Previous</span>'
            f'<span class="pager-title">{html.escape(older.headline)}</span>'
            "</a>"
        )
    if newer is not None:
        pager_parts.append(
            f'<a href="../../{newer.slug_path}">'
            '<span class="pager-dir">Next</span>'
            f'<span class="pager-title">{html.escape(newer.headline)}</span>'
            "</a>"
        )
    pager_parts.append('<a class="pager-home" href="../../archive/">All editions</a>')
    pager_parts.append('<a class="pager-home" href="../../index.html">Latest edition</a>')
    pager = "\n".join(pager_parts)
    changed = update.section("what changed today")
    vision = update.section("vision for")
    assert changed is not None and vision is not None
    later_sections = [
        section
        for section in update.sections
        if section is not changed and section is not vision
    ]
    later_html = []
    for section in later_sections:
        classes = "commentary"
        if section.key == SOCIETY_TITLE.lower():
            classes = "commentary society-points"
        later_html.append(
            f'<section class="{classes}">\n'
            f'  <h2 id="{slugify(section.title)}">{html.escape(section.title)}</h2>\n'
            f'  <div class="body">\n'
            f'{indent(md_to_html(section.body_md), 4)}\n'
            f'  </div>\n'
            f'</section>'
        )
    main = f"""
<article>
  {revision_heading(update)}
  <section class="changed" aria-labelledby="what-changed-today">
    <h2 id="what-changed-today">What changed today</h2>
    <div class="body">
{indent(md_to_html(changed.body_md), 6)}
    </div>
  </section>
  {vision_revised_line(update)}
  <details class="vision-fold">
    <summary>Show the full vision</summary>
    <div class="body">
      <h2 id="{slugify(vision.title)}">{html.escape(vision.title)}</h2>
{indent(md_to_html(vision.body_md), 6)}
    </div>
  </details>
{indent(chr(10).join(later_html), 2)}
  <p class="source"><a href="update.md">Markdown source</a></p>
</article>
<nav class="pager" aria-label="Other editions">
{indent(pager, 2)}
</nav>
"""
    title = f"{update.summary} — {SITE_TITLE}"
    description = f"{update.summary} Horizon {long_date(update.horizon)}."
    return page(title, description, 2, main)


def render_archive(updates: list[Update]) -> str:
    items: list[str] = []
    for update in updates:
        revised_pill = ""
        if update.revises_vision():
            revised_pill = f' <span class="pill pill-revised">{VISION_BANNER}</span>'
        items.append(
            "<li>\n"
            f'  <a href="../{update.slug_path}">\n'
            '    <span class="item-meta">'
            f'<time datetime="{update.published.isoformat()}">{html.escape(long_date(update.published))}</time> '
            f'<span class="pill">Horizon {update.horizon.year}</span>'
            f"{revised_pill}"
            "</span>\n"
            '    <span class="change-label">What changed</span>\n'
            f'    <span class="item-title">{html.escape(update.summary)}</span>\n'
            f'    <span class="item-name">{html.escape(update.headline)}</span>\n'
            "  </a>\n"
            "</li>"
        )
    main = f"""
<h1>Editions</h1>
<p class="dek">Every weekday edition, newest first. Each row is the day's news read against the living vision. The vision text changes only on a day that revises it. The horizon is ten years after that day's date.</p>
<ul class="takeaways">
{indent(chr(10).join(items), 2)}
</ul>
"""
    return page(
        f"Editions — {SITE_TITLE}",
        "Every weekday edition, newest first. The vision text changes only when an edition revises it.",
        1,
        main,
    )


def render_404() -> str:
    main = """
<h1>Page not found</h1>
<p class="dek">That page is not part of the forecast.</p>
<p class="more"><a href="index.html">Latest edition</a></p>
"""
    return page(f"Page not found — {SITE_TITLE}", TAGLINE, 0, main)


def write_current(update: Update) -> None:
    vision = update.section("vision for")
    assert vision is not None
    text = (
        "---\n"
        f"date: {update.published.isoformat()}\n"
        f"horizon: {update.horizon.isoformat()}\n"
        f"vision_revised: {update.vision_revised_on().isoformat()}\n"
        f"headline: {yaml_quote(update.headline)}\n"
        f"summary: {yaml_quote(update.summary)}\n"
        f"source: {update.slug_path}update.md\n"
        "---\n\n"
        f"{vision.full_md.strip()}\n"
    )
    path = ROOT / "vision" / "current.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(updates: list[Update]) -> None:
    payload = {
        "title": SITE_TITLE,
        "tagline": TAGLINE,
        "updates": [
            {
                "date": update.published.isoformat(),
                "horizon": update.horizon.isoformat(),
                "vision_revised": update.vision_revised_on().isoformat(),
                "headline": update.headline,
                "summary": update.summary,
                "path": update.slug_path,
            }
            for update in updates
        ],
    }
    path = UPDATES_DIR / "updates.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def clean_stale_pages(updates: list[Update]) -> None:
    live = {update.folder.resolve() for update in updates}
    for page_path in UPDATES_DIR.glob("*/index.html"):
        if page_path.parent.resolve() not in live:
            page_path.unlink()
            print(f"removed stale {page_path.relative_to(ROOT)}")


STYLES = """/* Generated by scripts/build_site.py. Edit that file and rebuild. */
:root {
  color-scheme: light;
  --bg: #f6f5f2;
  --text: #1a1d21;
  --muted: #4e555d;
  --accent: #1f5c99;
  --pill-bg: #e5eef6;
  --pill-text: #1a4e80;
  --line: #e2e0da;
  --selection: #d5e4f5;
  --code-bg: #e5eef6;
}

@media (prefers-color-scheme: dark) {
  :root {
    color-scheme: dark;
    --bg: #12161b;
    --text: #eceae4;
    --muted: #b0b6bd;
    --accent: #9ec4ee;
    --pill-bg: #1c2c3d;
    --pill-text: #c5ddf6;
    --line: #2c333c;
    --selection: #1f5c99;
    --code-bg: #1c2c3d;
  }
}

*,
*::before,
*::after {
  box-sizing: border-box;
}

html {
  -webkit-text-size-adjust: 100%;
}

body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: Inter, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  font-size: 1.0625rem;
  line-height: 1.65;
  -webkit-font-smoothing: antialiased;
}

body::before {
  content: "";
  display: block;
  height: 4px;
  background: var(--accent);
}

::selection {
  background: var(--selection);
  color: var(--text);
}

.skip {
  position: absolute;
  left: 0.75rem;
  top: 0.75rem;
  padding: 0.35rem 0.7rem;
  background: var(--bg);
  color: var(--accent);
  font-weight: 600;
  text-decoration: none;
  transform: translateY(-160%);
}

.skip:focus {
  transform: none;
}

.wrap {
  width: min(100%, calc(680px + 2.5rem));
  margin: 0 auto;
  padding: 2.25rem 1.25rem 3.5rem;
}

header {
  margin-bottom: 2.75rem;
}

.site-title {
  color: var(--accent);
  font-size: 1.05rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  text-decoration: none;
}

.site-title:hover {
  text-decoration: underline;
  text-underline-offset: 0.18em;
}

.tagline {
  margin: 0.4rem 0 0;
  color: var(--muted);
  font-size: 0.98rem;
  line-height: 1.5;
}

.revision-name {
  margin: 0.9rem 0 0;
  color: var(--muted);
  font-size: 0.78rem;
  font-weight: 600;
  letter-spacing: 0.07em;
  line-height: 1.4;
  text-transform: uppercase;
}

h1 {
  margin: 0.35rem 0 1.5rem;
  font-size: clamp(1.7rem, 4.6vw, 2.3rem);
  font-weight: 700;
  letter-spacing: -0.028em;
  line-height: 1.18;
  text-wrap: balance;
}

article h1 {
  font-size: clamp(1.2rem, 3.2vw, 1.5rem);
  letter-spacing: -0.015em;
  line-height: 1.28;
}

h2 {
  margin: 0 0 0.35rem;
  color: var(--muted);
  font-size: 0.78rem;
  font-weight: 600;
  letter-spacing: 0.07em;
  line-height: 1.4;
  text-transform: uppercase;
}

p {
  overflow-wrap: break-word;
}

.kicker {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.45rem 0.7rem;
  margin: 0;
}

time {
  color: var(--muted);
  font-size: 0.95rem;
}

.pill {
  display: inline-block;
  padding: 0.18rem 0.62rem;
  border-radius: 999px;
  background: var(--pill-bg);
  color: var(--pill-text);
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.01em;
  line-height: 1.4;
}

.pill-revised {
  background: var(--accent);
  color: var(--bg);
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.vision-banner {
  margin: 0 0 1.15rem;
  padding: 0.95rem 1rem;
  background: var(--accent);
  color: var(--bg);
  font-size: clamp(1.45rem, 4vw, 1.85rem);
  font-weight: 700;
  letter-spacing: 0.14em;
  line-height: 1.15;
  text-align: center;
}

.vision-revised {
  margin: 1.85rem 0 0.85rem;
  padding: 0.75rem 0.95rem;
  border: 1px solid var(--line);
  border-left: 3px solid var(--accent);
  border-radius: 2px;
  background: var(--pill-bg);
  color: var(--text);
  font-size: 1.05rem;
  font-weight: 600;
  line-height: 1.45;
}

.vision-revised time {
  color: var(--text);
  font-size: inherit;
  font-weight: 700;
}

.dek {
  margin: 0.2rem 0 2rem;
  color: var(--muted);
  font-size: 1.125rem;
  line-height: 1.5;
}

.changed,
.forecast,
.commentary,
.society-points {
  margin: 0 0 2.5rem;
}

.changed {
  padding-left: 1rem;
  border-left: 3px solid var(--accent);
}

.changed .body,
.forecast .body,
.commentary .body,
.society-points .body {
  margin-top: 0.85rem;
}

.forecast-note {
  margin: 0.35rem 0 0.9rem;
  color: var(--muted);
  font-size: 0.98rem;
  line-height: 1.5;
}

.vision-fold {
  margin: 0.35rem 0 1.5rem;
}

.vision-fold summary {
  display: inline-block;
  padding: 0.15rem 0;
  color: var(--accent);
  font-weight: 600;
  line-height: 1.4;
  cursor: pointer;
}

.vision-fold summary:hover {
  text-decoration: underline;
  text-underline-offset: 0.16em;
}

.vision-fold .body {
  margin-top: 1.15rem;
}

.body {
  font-size: 1.125rem;
  line-height: 1.7;
}

.body p,
.body ul,
.body ol,
.body blockquote,
.body pre {
  margin: 0 0 1.15rem;
}

.body p:last-child,
.body ul:last-child,
.body ol:last-child,
.body blockquote:last-child,
.body pre:last-child {
  margin-bottom: 0;
}

.body h2 {
  margin: 2.75rem 0 0.9rem;
}

.body h2:first-child {
  margin-top: 0;
}

.body h3 {
  margin: 1.9rem 0 0.6rem;
  color: var(--text);
  font-size: 1.2rem;
  font-weight: 600;
  letter-spacing: -0.02em;
  line-height: 1.3;
  text-transform: none;
}

.body a {
  color: var(--accent);
  text-underline-offset: 0.16em;
}

.body ul,
.body ol {
  padding-left: 1.25rem;
}

.body li {
  margin: 0.4rem 0;
}

.body li::marker {
  color: var(--accent);
}

.society-points .body li {
  margin: 0.7rem 0;
}

.body blockquote {
  padding-left: 1rem;
  border-left: 3px solid var(--line);
}

.body pre {
  padding: 0.9rem 1rem;
  overflow: auto;
  background: var(--code-bg);
  border-radius: 6px;
  font-size: 0.92rem;
  line-height: 1.5;
}

.body code {
  font-family: ui-monospace, "Cascadia Code", "Segoe UI Mono", Menlo, Consolas, monospace;
}

strong {
  font-weight: 600;
}

.source {
  margin: 1.6rem 0 0;
  color: var(--muted);
  font-size: 0.95rem;
  line-height: 1.55;
}

.source a {
  color: var(--accent);
}

.takeaways {
  margin: 0;
  padding: 0;
  list-style: none;
}

.takeaways a {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.4rem;
  padding: 1rem 0;
  border-top: 1px solid var(--line);
  color: inherit;
  text-decoration: none;
}

.takeaways li:last-child a {
  border-bottom: 1px solid var(--line);
}

.item-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem 0.6rem;
}

.change-label {
  color: var(--muted);
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.06em;
  line-height: 1.3;
  text-transform: uppercase;
}

.item-title {
  font-size: 1.08rem;
  font-weight: 600;
  letter-spacing: -0.015em;
  line-height: 1.35;
}

.item-name {
  color: var(--muted);
  font-size: 0.95rem;
  line-height: 1.4;
}

.takeaways a:hover .item-title,
.takeaways a:focus-visible .item-title {
  color: var(--accent);
}

.more {
  margin: 1.2rem 0 0;
}

.more a,
.pager a {
  color: var(--accent);
  font-weight: 600;
  text-decoration: none;
}

.more a:hover,
.pager a:hover {
  text-decoration: underline;
  text-underline-offset: 0.16em;
}

.pager {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 1rem;
  margin-top: 3rem;
  padding-top: 1.5rem;
  border-top: 1px solid var(--line);
}

.pager-dir {
  display: block;
  margin-bottom: 0.15rem;
  color: var(--muted);
  font-size: 0.72rem;
  font-weight: 600;
  letter-spacing: 0.06em;
  line-height: 1.3;
  text-transform: uppercase;
}

.pager-title {
  display: block;
  color: var(--text);
  font-weight: 600;
  line-height: 1.35;
}

.pager a:hover .pager-title,
.pager a:focus-visible .pager-title {
  color: var(--accent);
}

.pager-home {
  font-weight: 600;
}

footer {
  margin-top: 3.75rem;
  padding-top: 1.15rem;
  border-top: 1px solid var(--line);
  color: var(--muted);
  font-size: 0.875rem;
  line-height: 1.55;
}

footer p {
  margin: 0.3rem 0;
}

a:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 3px;
  border-radius: 2px;
}

@media (min-width: 720px) {
  .wrap {
    padding-top: 4.5rem;
    padding-bottom: 5rem;
  }

  header {
    margin-bottom: 3.25rem;
  }
}

@media (max-width: 380px) {
  .wrap {
    padding-left: 1rem;
    padding-right: 1rem;
  }

  .body {
    font-size: 1.0625rem;
  }
}
"""

FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" role="img" aria-label="EU in 10 years">
  <rect width="32" height="32" rx="7" fill="#1f5c99"/>
  <circle cx="16" cy="11" r="2.1" fill="#f6f5f2"/>
  <path d="M6.5 22.5h19" stroke="#f6f5f2" stroke-width="1.8" stroke-linecap="round"/>
</svg>
"""

README = """# EU in 10 years

A weekday edition of a ten-year forecast of the European Union. The horizon is the publication date plus ten years. It is never a fixed year. The site is in English.

Publish an edition every weekday, even when the vision does not change. The edition leads with the news. For each story, say whether it strengthens, weakens, leaves uncertain, or does not move the living vision. The vision text stays stable. Copy it forward word for word, except a light roll of the pictured calendar date, unless a material change forces a real rewrite.

When the vision is rewritten, say so loudly. Lead with **VISION REVISED**. Use those capitals in the headline or the summary. The builder also prints a banner on that day. When `vision_revised` is earlier than the edition date, the vision was carried forward. Do not use the banner then.

A chair gathers the news. bot Pufendorf, bot Popper, and bot Socrates comment. bot Pufendorf speaks to sovereignty, natural law, and the duties of states. bot Popper speaks to the open society, piecemeal reform, and the refusal to treat history as a script. bot Socrates asks the questions that unsettle a confident forecast.

The site is static. Links in the HTML are relative, so the pages work whether GitHub Pages serves them at `/eu-in-10-years/` or at a domain root. The path case does not matter to those links.

## Read

- `index.html` — the day's news, the vision-revised date, the vision folded, then Society in ten points in full when the latest edition has it, then the edition list
- `archive/index.html` — every edition, newest first. A rewrite day is marked VISION REVISED
- `updates/YYYY-MM-DD/index.html` — that day's news, the vision-revised date, the full vision folded underneath and, from 2026-10-02, Society in ten points last
- `updates/updates.json` — the same list, including `vision_revised`, for anything that wants data rather than HTML
- `vision/current.md` — the latest full vision, regenerated from the newest update, including `vision_revised`
- `vision/society-ten-points.md` — seed lines to copy into editions dated 2026-10-02 and later

## Add a weekday update

Create `updates/YYYY-MM-DD/update.md`. The folder name and the `date` field must match. `horizon` must be that date plus ten years. When the day is 29 February and the horizon year is not a leap year, use 28 February.

`vision_revised` is the date the living vision text was last rewritten. On a carry-forward day it stays on that earlier date. On a rewrite day it equals `date`. Editions before 2026-10-05 may omit the field. The builder then treats the edition date as the day the text was written.

```yaml
---
date: 2026-10-05
horizon: 2036-10-05
vision_revised: 2026-09-30
headline: Short title of the day's news
summary: One line on what the news does to the vision.
---
```

`summary` is the day in one line. It is the title of the day and the line the timeline shows. `headline` is a short label. It is not the line the reader meets first. On a day that rewrites the vision, start the summary or the headline with `VISION REVISED`.

The body uses these sections, in order:

1. `## What changed today` — the primary note. Open with a changelog of bullets (strengthened, weakened, left uncertain, not moved). Then a short narrative. On a carry-forward day, say that the vision text is unchanged and name the date it was last revised. Do not treat a deeper reading of an old path as a rewrite.
2. `## Vision for YYYY` — the full living forecast, about 600 to 1300 words, naming the horizon year. Copy the previous vision forward. Change the pictured horizon date only, unless the news forces a material rewrite.
3. `## Philosophers` — brief attributed notes from bot Pufendorf, bot Popper, and bot Socrates
4. `## Falsifiers` — optional; what evidence would force this vision to be revised
5. `## Society in ten points` — required last section on editions dated 2026-10-02 and later, after Philosophers and after Falsifiers when that section is present. Editions before that date do not include it. The ten labels stay fixed. Start from `vision/society-ten-points.md` and carry the lines forward. Rewrite a line only when the vision itself has a material social change, not when the day's news only deepens an already-named path.

`vision/society-ten-points.md` is a source file. The builder checks its labels and does not rewrite it.

The builder prints `Vision last revised: …` beside the vision on the front page and on each edition page. When `vision_revised` equals the edition date, it also prints a VISION REVISED banner at the top of that page and in the edition list.

Rebuild from the repository root, or from anywhere:

```bash
python3 scripts/build_site.py
```

The script uses only the Python 3 standard library. It rewrites the HTML, `vision/current.md`, `updates/updates.json`, `styles.css`, `favicon.svg`, `404.html`, `.nojekyll`, and this README. Edit the Markdown under `updates/`, and edit `scripts/build_site.py` for the design. Do not hand-edit the generated pages.

## Publish

Serve the `main` branch root with GitHub Pages. No build workflow is required: the HTML in the repository is the site. `.nojekyll` tells Pages to serve the files as they are.

The project URL is `https://arttuahola-beep.github.io/eu-in-10-years/`.
"""


def write_static() -> None:
    (ROOT / "styles.css").write_text(STYLES, encoding="utf-8")
    (ROOT / "favicon.svg").write_text(FAVICON, encoding="utf-8")
    (ROOT / "404.html").write_text(render_404(), encoding="utf-8")
    (ROOT / ".nojekyll").write_bytes(b"")
    (ROOT / "README.md").write_text(README, encoding="utf-8")


def check_calendar() -> None:
    if add_years(date(2026, 9, 29), 10) != date(2036, 9, 29):
        fail(["horizon arithmetic failed for 2026-09-29"])
    if add_years(date(2024, 2, 29), 10) != date(2034, 2, 28):
        fail(["horizon arithmetic failed for 29 February"])


def local_target(html_path: Path, href: str) -> Path | None:
    if href.startswith(("http://", "https://", "mailto:")):
        return None
    bare = href.split("#", 1)[0].split("?", 1)[0]
    if not bare:
        return None
    resolved = (html_path.parent / bare).resolve()
    if bare.endswith("/"):
        return resolved / "index.html"
    return resolved


def society_section_follows_vision(html_text: str) -> bool:
    """The society heading follows the vision fold, even if the day's note names it."""
    details_end = html_text.find("</details>")
    society_at = html_text.find('id="society-in-ten-points"')
    philosophers_link = html_text.find("#philosophers")
    archive_link = html_text.find('href="archive/"')
    return 0 <= details_end < society_at < philosophers_link < archive_link


def smoke(updates: list[Update]) -> None:
    errors: list[str] = []
    html_files = [
        ROOT / "index.html",
        ROOT / "archive" / "index.html",
        ROOT / "404.html",
    ]
    html_files.extend(update.folder / "index.html" for update in updates)
    required = html_files + [
        ROOT / "styles.css",
        ROOT / "favicon.svg",
        ROOT / ".nojekyll",
        ROOT / "README.md",
        ROOT / "vision" / "current.md",
        UPDATES_DIR / "updates.json",
    ]
    for path in required:
        if not path.is_file():
            errors.append(f"missing {path.relative_to(ROOT)}")

    for html_path in html_files:
        if not html_path.is_file():
            continue
        text = html_path.read_text(encoding="utf-8")
        for _, href in HREF_RE.findall(text):
            target = local_target(html_path, href)
            if target is None:
                continue
            if not target.is_file():
                errors.append(
                    f"{html_path.relative_to(ROOT)} links to {href}, which is not a file"
                )

    index = (ROOT / "index.html").read_text(encoding="utf-8") if (ROOT / "index.html").is_file() else ""
    archive = (
        (ROOT / "archive" / "index.html").read_text(encoding="utf-8")
        if (ROOT / "archive" / "index.html").is_file()
        else ""
    )
    if updates:
        latest = updates[0]
        update_html_path = latest.folder / "index.html"
        update_html = update_html_path.read_text(encoding="utf-8") if update_html_path.is_file() else ""
        if f'href="{latest.slug_path}#philosophers"' not in index:
            errors.append("index does not link to the latest update")
        if 'href="archive/"' not in index:
            errors.append("index does not link to the archive")
        if "What changed today" not in index or "Vision for" not in index:
            errors.append("index is missing the vision or today's note")
        if f"<h1>{inline(latest.summary)}</h1>" not in index:
            errors.append("index title should be the change summary, not the vision name")
        if index.find("What changed today") > index.find("Vision for"):
            errors.append("index should lead with what changed, before the vision")
        if "<details" not in index:
            errors.append("index should fold the rest of the vision")
        vision_section = latest.section("vision for")
        assert vision_section is not None
        vision_lead = next(
            (line.strip() for line in vision_section.body_md.splitlines() if line.strip()),
            "",
        )
        philosophers = latest.section("philosophers")
        pufendorf_sentence = ""
        if philosophers is not None:
            for line in philosophers.body_md.splitlines():
                if "bot Pufendorf" not in line:
                    continue
                prose = re.sub(r"^[-*\s]*\*\*[^*]+\*\*\s*", "", line).strip()
                pufendorf_sentence = prose.split(". ", 1)[0].strip()
                if pufendorf_sentence and not pufendorf_sentence.endswith("."):
                    pufendorf_sentence += "."
                break
        if pufendorf_sentence and pufendorf_sentence in index:
            errors.append("index should not repeat the bot excerpts")
        if f'href="../{latest.slug_path}"' not in archive:
            errors.append("archive does not link to the latest update")
        if f'<span class="item-title">{html.escape(latest.summary)}</span>' not in archive:
            errors.append("archive should lead each row with the change summary")
        if 'href="../../index.html"' not in update_html:
            errors.append("update page does not link home")
        if 'href="../../archive/"' not in update_html:
            errors.append("update page does not link to the archive")
        if not pufendorf_sentence or pufendorf_sentence not in update_html:
            errors.append("update page is missing the bot Pufendorf note")
        vision_text = (ROOT / "vision" / "current.md").read_text(encoding="utf-8")
        if not vision_lead or vision_lead not in vision_text:
            errors.append("vision/current.md does not hold the latest vision")
        if not vision_lead or vision_lead not in index:
            errors.append("index does not show the latest vision")
        data = json.loads((UPDATES_DIR / "updates.json").read_text(encoding="utf-8"))
        if data["updates"][0]["date"] != latest.published.isoformat():
            errors.append("updates.json is not ordered newest first")
        if data["updates"][0]["path"] != latest.slug_path:
            errors.append("updates.json path does not match the latest update")
        revised_line = vision_revised_line(latest)
        if revised_line not in index:
            errors.append("index is missing the vision last revised date")
        if revised_line not in update_html:
            errors.append("latest update is missing the vision last revised date")
        if not (
            0
            <= index.find("What changed today")
            < index.find("Vision last revised")
            < index.find("<details")
        ):
            errors.append(
                "index should show Vision last revised after today's note and before the vision"
            )
        if not (
            0
            <= update_html.find("What changed today")
            < update_html.find("Vision last revised")
            < update_html.find("<details")
        ):
            errors.append(
                "update page should show Vision last revised after today's note and before the vision"
            )
        if f"vision_revised: {latest.vision_revised_on().isoformat()}" not in vision_text:
            errors.append("vision/current.md is missing vision_revised")
        if data["updates"][0].get("vision_revised") != latest.vision_revised_on().isoformat():
            errors.append("updates.json is missing vision_revised on the latest edition")
        banner = 'class="vision-banner"'
        if latest.revises_vision():
            if not (0 <= index.find(banner) < index.find("<h1>")):
                errors.append("a revision day should lead the index with the VISION REVISED banner")
            if banner not in update_html:
                errors.append("a revision day should banner the update page")
            if f'pill-revised">{VISION_BANNER}' not in archive:
                errors.append("archive should mark a day that revises the vision")
        elif banner in index or banner in update_html:
            errors.append("a carry-forward day should not show the VISION REVISED banner")
        society = society_section(latest)
        if society is not None:
            if SOCIETY_TITLE not in index:
                errors.append("index is missing Society in ten points")
            if SOCIETY_TITLE not in update_html:
                errors.append("latest update is missing Society in ten points")
            for label in SOCIETY_LABELS:
                strong = f"<strong>{html.escape(label)}</strong>"
                if strong not in index:
                    errors.append(f"index is missing bold society label {label}")
                if strong not in update_html:
                    errors.append(f"latest update is missing bold society label {label}")
            if not society_section_follows_vision(index):
                errors.append(
                    "index should show Society in ten points after the vision fold "
                    "and before the philosophers and archive links"
                )
            falsifiers_at = update_html.find('id="falsifiers"')
            society_html_at = update_html.find('id="society-in-ten-points"')
            source_at = update_html.find('class="source"')
            if not (0 <= society_html_at < source_at):
                errors.append("update page should end the article with Society in ten points")
            if falsifiers_at >= 0 and not (falsifiers_at < society_html_at):
                errors.append("update page should place Society in ten points after Falsifiers")
        elif SOCIETY_TITLE in index:
            errors.append(
                "index should not invent Society in ten points when the latest edition has none"
            )
        for item in updates:
            page_html = (item.folder / "index.html").read_text(encoding="utf-8")
            if vision_revised_line(item) not in page_html:
                errors.append(
                    f"{item.published.isoformat()}: page is missing Vision last revised"
                )
            has_banner = 'class="vision-banner"' in page_html
            if item.revises_vision() and not has_banner:
                errors.append(
                    f"{item.published.isoformat()}: revision day is missing the VISION REVISED banner"
                )
            if not item.revises_vision() and has_banner:
                errors.append(
                    f"{item.published.isoformat()}: page shows VISION REVISED without a rewrite"
                )
            if society_section(item) is None and SOCIETY_TITLE in page_html:
                errors.append(
                    f"{item.published.isoformat()}: page includes Society in ten points "
                    "without that section in the edition"
                )

    if errors:
        fail(errors)


def _probe(
    published: date,
    sections: list[Section],
    vision_revised: date | None = None,
) -> Update:
    return Update(
        folder=Path("probe"),
        published=published,
        horizon=add_years(published, 10),
        headline="Probe",
        summary="Probe",
        body_md="",
        vision_revised=vision_revised,
        sections=sections,
    )


def _core_sections() -> list[Section]:
    return [
        Section("What changed today", "- **Set down.** Nothing.", ""),
        Section("Vision for 2036", "The Union holds.", "## Vision for 2036\n\nThe Union holds."),
        Section("Philosophers", "- **bot Pufendorf.** Duty.", ""),
    ]


def check_society_seed() -> None:
    path = ROOT / "vision" / "society-ten-points.md"
    if not path.is_file():
        fail([f"missing {path.relative_to(ROOT)}"])
    text = path.read_text(encoding="utf-8")
    errors: list[str] = []
    if "## Society in ten points" not in text:
        errors.append(f"{path.relative_to(ROOT)}: missing '## Society in ten points'")
    if SOCIETY_INTRO not in text:
        errors.append(
            f"{path.relative_to(ROOT)}: intro does not match the European Union wording"
        )
    labels = society_labels(text)
    if labels != list(SOCIETY_LABELS):
        found = "; ".join(labels) if labels else "(none)"
        errors.append(
            f"{path.relative_to(ROOT)}: seed labels must match the fixed ten; "
            f"found {len(labels)}: {found}"
        )
    if errors:
        fail(errors)


def check_society_gate() -> None:
    """Lock the 2026-10-02 cutoff and the home/update placement without a live edition."""
    errors: list[str] = []
    core = _core_sections()

    def problems(published: date, sections: list[Section]) -> list[str]:
        return society_problems(_probe(published, sections), Path("probe"))

    if problems(date(2026, 9, 30), core):
        errors.append("society gate required a section on 2026-09-30")
    if problems(date(2026, 10, 1), core):
        errors.append("society gate required a section on 2026-10-01")

    missing = problems(date(2026, 10, 2), core)
    if not any("missing section" in item for item in missing):
        errors.append("society gate did not reject a missing section on 2026-10-02")

    short = problems(
        date(2026, 10, 2),
        core + [Section(SOCIETY_TITLE, society_body(list(SOCIETY_LABELS[:-1])), "")],
    )
    if not any("exactly these 10" in item for item in short):
        errors.append("society gate did not reject a short list")

    renamed_labels = list(SOCIETY_LABELS)
    renamed_labels[0] = "Form of the government"
    renamed = problems(
        date(2026, 10, 2),
        core + [Section(SOCIETY_TITLE, society_body(renamed_labels), "")],
    )
    if not any("exactly these 10" in item for item in renamed):
        errors.append("society gate did not reject a changed label")

    extra = problems(
        date(2026, 10, 2),
        core + [Section(SOCIETY_TITLE, society_body(list(SOCIETY_LABELS) + ["Extra"]), "")],
    )
    if not any("exactly these 10" in item for item in extra):
        errors.append("society gate did not reject an eleventh point")

    good_sections = core + [
        Section("Falsifiers", "- A treaty.", ""),
        Section(SOCIETY_TITLE, society_body(), ""),
    ]
    good_errors = problems(date(2026, 10, 2), good_sections)
    if good_errors:
        errors.append(f"society gate rejected a valid section: {good_errors}")

    misplaced = problems(
        date(2026, 10, 2),
        core
        + [
            Section(SOCIETY_TITLE, society_body(), ""),
            Section("Falsifiers", "- A treaty.", ""),
        ],
    )
    if not any(
        "must follow Falsifiers" in item or "must be the last section" in item
        for item in misplaced
    ):
        errors.append("society gate did not reject a section placed before Falsifiers")

    html_without = render_index(_probe(date(2026, 9, 30), core))
    if SOCIETY_TITLE in html_without:
        errors.append("home invented Society in ten points for an edition that has none")
    if not (
        html_without.find("</details>")
        < html_without.find("#philosophers")
        < html_without.find('href="archive/"')
    ):
        errors.append("home without society should still link philosophers, then the archive")

    html_with = render_index(_probe(date(2026, 10, 2), good_sections))
    if not society_section_follows_vision(html_with):
        errors.append(
            "home should show Society in ten points after the vision fold "
            "and before the philosophers and archive links"
        )
    # The day's note may name the section. Placement is the heading, not the first mention.
    named = _probe(
        date(2026, 10, 19),
        [
            Section(
                "What changed today",
                f"Three lines in {SOCIETY_TITLE} change to match.",
                "",
            ),
            *_core_sections()[1:],
            Section("Falsifiers", "- A treaty.", ""),
            Section(SOCIETY_TITLE, society_body(), ""),
        ],
    )
    if not society_section_follows_vision(render_index(named)):
        errors.append(
            "home should keep Society in ten points after the vision fold "
            "when the day's note names that section"
        )
    for label in SOCIETY_LABELS:
        if f"<strong>{html.escape(label)}</strong>" not in html_with:
            errors.append(f"home render is missing bold society label {label}")

    update_html = render_update(_probe(date(2026, 10, 2), good_sections), [
        _probe(date(2026, 10, 2), good_sections)
    ])
    falsifiers_at = update_html.find('id="falsifiers"')
    society_html_at = update_html.find('id="society-in-ten-points"')
    source_at = update_html.find('class="source"')
    if not (0 <= falsifiers_at < society_html_at < source_at):
        errors.append("update page should place Society in ten points after Falsifiers and last")

    if errors:
        fail(errors)


def check_vision_banner_gate() -> None:
    """A rewrite day is loud. A carry-forward day shows the older date and no banner."""
    errors: list[str] = []
    core = _core_sections()
    opening = _probe(date(2026, 9, 30), core)
    carried = _probe(date(2026, 10, 5), core, date(2026, 9, 30))
    revised = _probe(
        date(2026, 10, 6),
        core,
        date(2026, 10, 6),
    )
    revised.headline = f"{VISION_BANNER}: probe"
    revised.summary = f"{VISION_BANNER}: the text moved"

    if vision_date_problems([carried, opening]):
        errors.append("carry-forward onto an earlier edition was rejected")

    bad = _probe(date(2026, 10, 5), core, date(2026, 10, 1))
    if not vision_date_problems([bad, opening]):
        errors.append("vision_revised pointing at a day with no edition was accepted")

    shouted = _probe(date(2026, 10, 5), core, date(2026, 9, 30))
    shouted.summary = f"{VISION_BANNER}: the text did not move"
    if not any(VISION_BANNER in item for item in vision_date_problems([shouted, opening])):
        errors.append(f"{VISION_BANNER} on a carry-forward day was accepted")

    carried_html = render_index(carried)
    if "Vision last revised" not in carried_html or "30 September 2026" not in carried_html:
        errors.append("carry-forward home is missing the vision revised date")
    if 'class="vision-banner"' in carried_html or VISION_BANNER in carried_html:
        errors.append("carry-forward home invented a VISION REVISED banner")
    if not (
        0
        <= carried_html.find("What changed today")
        < carried_html.find("Vision last revised")
        < carried_html.find("<details")
    ):
        errors.append(
            "vision revised date should sit between today's note and the vision fold"
        )

    revised_html = render_index(revised)
    if not (0 <= revised_html.find('class="vision-banner"') < revised_html.find("<h1>")):
        errors.append("revision day should lead the home page with the banner")
    if VISION_BANNER not in revised_html or "6 October 2026" not in revised_html:
        errors.append("revision day should show the banner and that day's revised date")

    revised_update = render_update(revised, [revised, carried])
    if 'class="vision-banner"' not in revised_update or "Vision last revised" not in revised_update:
        errors.append("revision day update page should show the banner and the date")
    carried_update = render_update(carried, [revised, carried])
    if 'class="vision-banner"' in carried_update:
        errors.append("carry-forward update page should not show the banner")
    if "30 September 2026" not in carried_update:
        errors.append("carry-forward update page is missing the vision revised date")

    legacy_html = render_index(opening)
    if 'class="vision-banner"' in legacy_html:
        errors.append("an edition without vision_revised should not show the banner")
    if "Vision last revised" not in legacy_html or "30 September 2026" not in legacy_html:
        errors.append("an edition without the field should still show a vision revised date")

    archive_html = render_archive([revised, carried, opening])
    if archive_html.count("pill-revised") != 1 or VISION_BANNER not in archive_html:
        errors.append("archive should mark only the edition that rewrote the vision")

    if errors:
        fail(errors)


def main() -> None:
    check_calendar()
    check_society_seed()
    check_society_gate()
    check_vision_banner_gate()
    updates = load_updates()
    clean_stale_pages(updates)
    latest = updates[0]
    (ROOT / "index.html").write_text(render_index(latest), encoding="utf-8")
    archive_dir = ROOT / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    (archive_dir / "index.html").write_text(render_archive(updates), encoding="utf-8")
    for update in updates:
        (update.folder / "index.html").write_text(
            render_update(update, updates), encoding="utf-8"
        )
    write_json(updates)
    write_current(latest)
    write_static()
    smoke(updates)
    vision = latest.section("vision for")
    assert vision is not None
    print(f"Built {len(updates)} update{'s' if len(updates) != 1 else ''}.")
    print(
        f"Latest {latest.published.isoformat()} → {latest.horizon.isoformat()} "
        f"({word_count(vision.full_md)} vision words): {latest.headline}"
    )


if __name__ == "__main__":
    main()
