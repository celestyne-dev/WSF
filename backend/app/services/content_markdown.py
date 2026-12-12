"""Hardening Batch C6a: Markdown <-> Studio content blocks.

Import: paste or upload Markdown, get the blocks the editors already use,
plus a report. Nothing is saved here: the editor applies the blocks to its
unsaved draft, and the normal save path (sanitize_editor_blocks, Studio
limits, version checks) still runs when the editor saves.

Rules (documented for editors in STUDIO_CONTENT_IMPORT_GUIDE.md):
- raw HTML is never passed through: tags are removed (their text kept) and
  reported;
- every element the editors cannot represent is reported with its line
  number, with what happened to it ("converted" or "not imported"); nothing
  is dropped silently;
- links keep only safe destinations (safe_link_url); others become text
  and are reported;
- limits are checked before anything else (size, block count) and the
  Studio limits (content_limits.block_problems) are reported as problems.

Export renders blocks back to the same dialect, so an export re-imports to
the same blocks (tested). Assessment answers are only written when the
caller asks for them (staff with the editing permission).
"""
import html
import json
import re

from app.services.content_blocks import (
    resolve_list_starts,
    safe_link_url,
    sanitize_content_blocks,
    unsafe_inline_problem,
    visible_text,
)
from app.services.content_limits import BLOCK_LABELS, block_problems

MAX_MARKDOWN_CHARS = 200_000
MAX_IMPORT_BLOCKS = 400

DEFAULT_TYPES = ("paragraph", "heading", "list", "blockquote", "pullquote", "image", "highlight", "divider")
TARGET_TYPES = {
    "page": DEFAULT_TYPES,
    "article": DEFAULT_TYPES + ("cta", "button", "relatedBlock"),
    "lesson": DEFAULT_TYPES + (
        "keyTakeaways", "caseStudy", "reflection", "tryThis", "checklist", "knowledgeCheck", "resourceLink",
        "furtherReading", "summary", "articleLink", "video", "material", "audio", "quiz", "assignment",
    ),
}
TYPE_LABELS = {
    "paragraph": "Paragraph", "heading": "Heading", "list": "List", "blockquote": "Quote", "pullquote": "Pull quote",
    "image": "Image", "highlight": "Callout", "divider": "Divider", **BLOCK_LABELS,
}

# ::: containers. Text containers take paragraphs; list containers take a
# Markdown list. Only offered where the target editor offers the block.
_LIST_CONTAINERS = {"keyTakeaways": "items", "checklist": "items", "reflection": "prompts"}
_TEXT_CONTAINERS = ("tryThis", "summary")
_CONTAINER_ALIASES = {
    "callout": "highlight", "note": "highlight", "highlight": "highlight", "pullquote": "pullquote",
    "keytakeaways": "keyTakeaways", "takeaways": "keyTakeaways", "checklist": "checklist", "reflection": "reflection",
    "trythis": "tryThis", "summary": "summary", "casestudy": "caseStudy", "video": "video",
}

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_DIVIDER_RE = re.compile(r"^(?:-{3,}|\*{3,}|_{3,})\s*$")
_FENCE_RE = re.compile(r"^(`{3,}|~{3,})\s*([\w-]*)\s*$")
_LIST_RE = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$")
_TASK_RE = re.compile(r"^\[( |x|X)\]\s+(.*)$")
_CONTAINER_OPEN_RE = re.compile(r"^:::\s*([A-Za-z]+)\s*(.*)$")
_CONTAINER_CLOSE_RE = re.compile(r"^:::\s*$")
_CALLOUT_RE = re.compile(r"^\[!(\w+)\]\s*(.*)$")
_TABLE_RE = re.compile(r"^\s*\|.*\|\s*$")
_IMAGE_LINE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]*)[^)]*\)\s*$")
_HTML_TAG_RE = re.compile(r"</?[A-Za-z][^<>]*>")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)


class _Report:
    def __init__(self):
        self.unsupported = []
        self.notices = []
        self._seen = set()

    def unsupported_element(self, line, element, action, detail=""):
        self.unsupported.append({"line": line, "element": element, "action": action, "detail": detail})

    def notice(self, message, once_key=None):
        if once_key:
            if once_key in self._seen:
                return
            self._seen.add(once_key)
        self.notices.append(message)


# --- inline -----------------------------------------------------------------

_INLINE_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\(([^)]*)\)")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(\s*<?((?:[^()\s<>]|\([^()\s]*\))*)>?(?:\s+\"[^\"]*\")?\s*\)")
_AUTOLINK_RE = re.compile(r"<(https?://[^>\s]+|mailto:[^>\s]+)>")
_CODE_RE = re.compile(r"`([^`]+)`")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_ITALIC_RE = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])|(?<![\w_])_(?!\s)(.+?)(?<!\s)_(?![\w_])")


def _inline(text, line, report, plain=False):
    """Markdown inline -> the limited HTML the sanitiser allows (or plain
    text). Escapes first, so no raw HTML ever survives."""
    if _HTML_TAG_RE.search(text):
        report.unsupported_element(line, "HTML tag", "converted", "Tags removed; their text was kept.")
        text = _HTML_TAG_RE.sub("", text)
    if "`" in text and _CODE_RE.search(text):
        report.notice("Inline code (`...`) is shown as plain text.", once_key="inline-code")
        text = _CODE_RE.sub(r"\1", text)

    def image(match):
        report.unsupported_element(line, "Image", "not imported",
                                   f'"{match.group(1) or match.group(2)}": add images with an Image block from the media library.')
        return ""

    text = _INLINE_IMAGE_RE.sub(image, text)

    links = []

    def link(match):
        label, url = match.group(1), match.group(2)
        safe = safe_link_url(url, allow_mailto=True)
        if not safe:
            report.unsupported_element(line, "Link", "converted", f'"{url}" is not a safe link; only the text was kept.')
            return label
        links.append((label, safe))
        return f"\x00{len(links) - 1}\x00"

    text = _LINK_RE.sub(link, text)

    def autolink(match):
        url = match.group(1)
        safe = safe_link_url(url, allow_mailto=True)
        if not safe:
            return url
        links.append((url, safe))
        return f"\x00{len(links) - 1}\x00"

    text = _AUTOLINK_RE.sub(autolink, text)
    text = html.escape(text, quote=False)
    if plain:
        text = _BOLD_RE.sub(lambda m: m.group(1) or m.group(2), text)
        text = _ITALIC_RE.sub(lambda m: m.group(1) or m.group(2), text)
        text = re.sub(r"\x00(\d+)\x00", lambda m: html.escape(links[int(m.group(1))][0], quote=False), text)
        return html.unescape(text).strip()
    text = _BOLD_RE.sub(lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", text)
    text = _ITALIC_RE.sub(lambda m: f"<em>{m.group(1) or m.group(2)}</em>", text)

    def restore(match):
        label, url = links[int(match.group(1))]
        inner = _BOLD_RE.sub(lambda m: f"<strong>{m.group(1) or m.group(2)}</strong>", html.escape(label, quote=False))
        return f'<a href="{html.escape(url)}">{inner}</a>'

    return re.sub(r"\x00(\d+)\x00", restore, text).strip()


def _join_lines(lines, start_line, report, plain=False):
    parts = []
    for offset, raw in enumerate(lines):
        hard_break = raw.endswith("  ") or raw.endswith("\\")
        piece = _inline(raw.strip().rstrip("\\").strip(), start_line + offset, report, plain=plain)
        parts.append(piece + ("<br>" if hard_break and not plain and offset < len(lines) - 1 else ""))
    text = ""
    for piece in parts:
        text = piece if not text else (text + piece if text.endswith("<br>") else f"{text} {piece}")
    return text


# --- parsing ----------------------------------------------------------------

def _parse_list(lines, start, report):
    """-> (block-ish dict {style, items, start, task}, next index)."""
    first = _LIST_RE.match(lines[start])
    ordered = first.group(2)[0].isdigit()
    base_indent = len(first.group(1))
    items, tasks, i = [], [], start
    current = None
    nested_reported = False
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            # A blank line ends the list unless the next line continues it.
            nxt = lines[i + 1] if i + 1 < len(lines) else ""
            m = _LIST_RE.match(nxt)
            if m and len(m.group(1)) == base_indent and m.group(2)[0].isdigit() == ordered:
                i += 1
                continue
            break
        m = _LIST_RE.match(line)
        if m:
            indent = len(m.group(1))
            if indent > base_indent:
                if not nested_reported:
                    report.unsupported_element(i + 1, "Nested list", "converted", "Nested items were moved to the main list.")
                    nested_reported = True
            elif m.group(2)[0].isdigit() != ordered:
                break
            current = [m.group(3)]
            items.append((i + 1, current))
            i += 1
            continue
        if current is not None and (line.startswith("  ") or line.startswith("\t")):
            current.append(line.strip())
            i += 1
            continue
        break
    out_items = []
    for line_no, parts in items:
        text = " ".join(p.strip() for p in parts)
        task = _TASK_RE.match(text)
        tasks.append(bool(task))
        if task:
            text = task.group(2)
        out_items.append((line_no, text))
    start_number = int(first.group(2)[:-1]) if ordered else 1
    return {"ordered": ordered, "items": out_items, "start": start_number, "all_tasks": bool(tasks) and all(tasks)}, i


def _list_block(parsed, report):
    items = [_inline(text, line, report) for line, text in parsed["items"]]
    block = {"type": "list", "style": "number" if parsed["ordered"] else "bullet", "items": items}
    if parsed["ordered"] and parsed["start"] != 1:
        block["numberingMode"] = "custom"
        block["startNumber"] = parsed["start"]
    return block


def _split_paragraphs(lines):
    groups, current, start = [], [], None
    for idx, line in lines:
        if line.strip():
            if not current:
                start = idx
            current.append(line)
        elif current:
            groups.append((start, current))
            current = []
    if current:
        groups.append((start, current))
    return groups


def _container_block(kind, title, body, open_line, target, report):
    """One ::: container -> a block (or a Callout when the target editor does
    not offer that block type)."""
    allowed = TARGET_TYPES[target]
    numbered = [(open_line + 1 + n, line) for n, line in enumerate(body)]
    list_items, text_lines = [], []
    i = 0
    while i < len(body):
        if _LIST_RE.match(body[i]):
            parsed, nxt = _parse_list(body, i, report)
            list_items.extend((open_line + 1 + line_no - 1, text) for line_no, text in parsed["items"])
            i = nxt
            continue
        text_lines.append(numbered[i])
        i += 1
    paragraphs = [_join_lines(group, start + 1, report) for start, group in _split_paragraphs(text_lines)]
    text = "<br><br>".join(p for p in paragraphs if p)
    plain_title = _inline(title, open_line, report, plain=True)

    if kind == "video":
        url = (text_lines[0][1].strip() if text_lines else "")
        notes = [p for p in _split_paragraphs(text_lines[1:])]
        block = {"type": "video", "title": plain_title, "url": url,
                 "notes": "<br><br>".join(_join_lines(g, s + 1, report) for s, g in notes)}
        if kind not in allowed:
            report.unsupported_element(open_line, "Video", "not imported", "Videos can only be added to lessons.")
            return None
        return block
    if kind not in allowed and kind != "highlight":
        report.unsupported_element(open_line, f"{TYPE_LABELS.get(kind, kind)} block", "converted",
                                   "This editor has no such block; it became a Callout.")
        kind = "highlight"
    if kind == "highlight":
        block = {"type": "highlight", "title": plain_title, "text": text, "listStyle": None, "items": []}
        if list_items:
            block["listStyle"] = "bullet"
            block["items"] = [_inline(t, line, report) for line, t in list_items]
        return block
    if kind == "pullquote":
        return {"type": "pullquote", "text": text, "attribution": plain_title}
    if kind in _LIST_CONTAINERS:
        field = _LIST_CONTAINERS[kind]
        plain_items = kind != "keyTakeaways"
        values = [_inline(t, line, report, plain=plain_items) for line, t in list_items]
        if text:
            report.notice(f"Line {open_line}: text outside the list in a {TYPE_LABELS[kind]} block was added as an item.")
            values = [visible_text(text) if plain_items else text] + values
        return {"type": kind, "title": plain_title, field: values}
    if kind in _TEXT_CONTAINERS:
        return {"type": kind, "title": plain_title, "text": text}
    if kind == "caseStudy":
        return {"type": "caseStudy", "title": plain_title, "text": text,
                "questions": [_inline(t, line, report, plain=True) for line, t in list_items]}
    return None


def _block_from_json(raw, line, target, report):
    try:
        value = json.loads(raw)
    except ValueError as exc:
        report.unsupported_element(line, "wsf-block", "not imported", f"Not valid JSON ({exc.msg}, line {exc.lineno}).")
        return []
    values = value if isinstance(value, list) else [value]
    out = []
    for item in values:
        kind = item.get("type") if isinstance(item, dict) else None
        if kind not in TARGET_TYPES[target]:
            report.unsupported_element(line, "wsf-block", "not imported",
                                       f'"{kind}" blocks are not available here.' if kind else "Each block needs a \"type\".")
            continue
        out.append(dict(item))
    return out


def markdown_to_blocks(markdown, target="page"):
    """-> {"blocks", "title", "report": {...}} (blocks NOT yet sanitized)."""
    report = _Report()
    text = markdown.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿")
    if _HTML_COMMENT_RE.search(text):
        report.notice("HTML comments were removed.", once_key="comments")
        text = _HTML_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
    lines = text.split("\n")
    blocks, title, i = [], None, 0

    if lines and lines[0].strip() == "---":
        end = next((n for n in range(1, len(lines)) if lines[n].strip() == "---"), None)
        if end is not None:
            keys = [ln.split(":", 1)[0].strip() for ln in lines[1:end] if ":" in ln]
            report.unsupported_element(1, "Front matter", "not imported",
                                       f"Fields ({', '.join(keys) or 'none'}) are not applied: set them in the editor.")
            i = end + 1

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        n = i + 1
        if not stripped:
            i += 1
            continue

        fence = _FENCE_RE.match(stripped)
        if fence:
            marker, info = fence.group(1), fence.group(2).lower()
            j = i + 1
            while j < len(lines) and not lines[j].strip().startswith(marker[0] * len(marker)):
                j += 1
            body = lines[i + 1:j]
            if info in ("wsf-block", "wsf"):
                blocks.extend(_block_from_json("\n".join(body), n, target, report))
            elif any(b.strip() for b in body):
                report.unsupported_element(n, "Code block", "converted", "Shown as plain text with line breaks.")
                blocks.append({"type": "paragraph", "text": "<br>".join(html.escape(b, quote=False) for b in body)})
            i = j + 1
            continue

        container = _CONTAINER_OPEN_RE.match(stripped)
        if container:
            name = container.group(1).lower()
            j = i + 1
            while j < len(lines) and not _CONTAINER_CLOSE_RE.match(lines[j].strip()):
                j += 1
            kind = _CONTAINER_ALIASES.get(name)
            if kind is None:
                report.unsupported_element(n, f":::{container.group(1)}", "converted",
                                           "Unknown container; its text became paragraphs.")
                for start, group in _split_paragraphs([(i + 1 + k, ln) for k, ln in enumerate(lines[i + 1:j])]):
                    blocks.append({"type": "paragraph", "text": _join_lines(group, start + 1, report)})
            else:
                block = _container_block(kind, container.group(2).strip(), lines[i + 1:j], n, target, report)
                if block:
                    blocks.append(block)
            if j >= len(lines):
                report.notice(f"Line {n}: the ::: block was never closed; it ran to the end of the text.")
            i = j + 1
            continue

        heading = _HEADING_RE.match(stripped)
        if heading:
            level = len(heading.group(1))
            text_value = _inline(heading.group(2), n, report, plain=True)
            if level == 1:
                if title is None and not blocks:
                    title = text_value
                    report.notice("The first H1 heading was treated as the title (not added as a block).")
                    i += 1
                    continue
                report.notice(f"Line {n}: H1 heading became H2 (the title is set separately).")
                level = 2
            elif level > 4:
                report.notice(f"Line {n}: H{level} heading became H4 (the deepest level available).")
                level = 4
            blocks.append({"type": "heading", "level": level, "text": text_value})
            i += 1
            continue

        if _DIVIDER_RE.match(stripped):
            blocks.append({"type": "divider"})
            i += 1
            continue

        if _TABLE_RE.match(line):
            j = i
            while j < len(lines) and _TABLE_RE.match(lines[j]):
                j += 1
            report.unsupported_element(n, "Table", "not imported",
                                       f"{j - i} table lines. Use a list or headings, or add the table as an image.")
            i = j
            continue

        image = _IMAGE_LINE_RE.match(stripped)
        if image:
            report.unsupported_element(n, "Image", "not imported",
                                       f'"{image.group(1) or image.group(2)}": add images with an Image block from the media library.')
            i += 1
            continue

        if _LIST_RE.match(line):
            parsed, i = _parse_list(lines, i, report)
            if parsed["all_tasks"] and "checklist" in TARGET_TYPES[target]:
                blocks.append({"type": "checklist", "title": "",
                               "items": [_inline(t, ln, report, plain=True) for ln, t in parsed["items"]]})
            else:
                if parsed["all_tasks"]:
                    report.notice(f"Line {n}: task boxes ([ ]) became a normal list here.")
                blocks.append(_list_block(parsed, report))
            continue

        if stripped.startswith(">"):
            j = i
            quote = []
            while j < len(lines) and lines[j].strip().startswith(">"):
                quote.append(re.sub(r"^\s*>\s?", "", lines[j]))
                j += 1
            callout = _CALLOUT_RE.match(quote[0].strip()) if quote else None
            if callout:
                block = _container_block("highlight", callout.group(2) or callout.group(1).title(), quote[1:], n, target, report)
                blocks.append(block)
            else:
                attribution = ""
                if quote and re.match(r"^\s*(—|--|–)\s*\S", quote[-1]):
                    attribution = re.sub(r"^\s*(—|--|–)\s*", "", quote.pop())
                if any(_LIST_RE.match(q) for q in quote):
                    report.unsupported_element(n, "List inside a quote", "converted", "The items became quote text.")
                paragraphs = [_join_lines(g, n + s, report) for s, g in _split_paragraphs(list(enumerate(quote)))]
                blocks.append({"type": "blockquote", "text": "<br><br>".join(paragraphs),
                               "attribution": _inline(attribution, n, report, plain=True)})
            i = j
            continue

        j = i
        para = []
        while j < len(lines) and lines[j].strip() and not (
            _HEADING_RE.match(lines[j].strip()) or _FENCE_RE.match(lines[j].strip()) or _LIST_RE.match(lines[j])
            or lines[j].strip().startswith(">") or _CONTAINER_OPEN_RE.match(lines[j].strip())
            or (_DIVIDER_RE.match(lines[j].strip()) and j > i) or _TABLE_RE.match(lines[j])
        ):
            para.append(lines[j])
            j += 1
        if not para:  # a line no rule took (defensive): keep it as text
            para, j = [line], i + 1
        text_value = _join_lines(para, n, report)
        if text_value:
            blocks.append({"type": "paragraph", "text": text_value})
        i = j

    return {"blocks": blocks, "title": title, "report": report}


def _words(block):
    total = 0
    for key, value in block.items():
        if key in ("type", "id", "url", "provider", "articleSlug", "resourceSlug", "articleSlugs", "materialId", "media",
                   "style", "listStyle", "level", "align", "kind", "source", "numberingMode", "captionsUrl", "buttonUrl"):
            continue
        if isinstance(value, str):
            total += len(visible_text(value).split())
        elif isinstance(value, list):
            for item in value:
                if isinstance(item, str):
                    total += len(visible_text(item).split())
                elif isinstance(item, dict):
                    total += _words(item)
        elif isinstance(value, dict):
            total += _words(value)
    return total


def block_stats(blocks):
    by_type = {}
    for b in blocks:
        by_type[b.get("type")] = by_type.get(b.get("type"), 0) + 1
    return {
        "blocks": len(blocks),
        "words": sum(_words(b) for b in blocks),
        "byType": [{"type": t, "label": TYPE_LABELS.get(t, t), "count": c} for t, c in by_type.items()],
    }


def import_markdown(markdown, target="page"):
    """Validate + convert. Never raises for content problems: everything is
    in the result, so the editor can show it and the author can fix it."""
    if target not in TARGET_TYPES:
        raise ValueError("unknown target")
    if not isinstance(markdown, str) or not markdown.strip():
        return {"ok": False, "errors": ["Paste or upload some Markdown first."], "blocks": [], "title": None,
                "stats": block_stats([]), "unsupported": [], "notices": [], "problems": []}
    if len(markdown) > MAX_MARKDOWN_CHARS:
        return {"ok": False, "errors": [f"The text is {len(markdown):,} characters; the import limit is {MAX_MARKDOWN_CHARS:,}. "
                                        "Split it into smaller parts."],
                "blocks": [], "title": None, "stats": block_stats([]), "unsupported": [], "notices": [], "problems": []}
    parsed = markdown_to_blocks(markdown, target)
    raw = parsed["blocks"]
    report = parsed["report"]
    errors = []
    if len(raw) > MAX_IMPORT_BLOCKS:
        errors.append(f"The text makes {len(raw)} blocks; the import limit is {MAX_IMPORT_BLOCKS}. Split it into smaller parts.")
    problems = list(block_problems(raw))
    for index, block in enumerate(raw, start=1):
        for value in _strings_of(block):
            problem = unsafe_inline_problem(value)
            if problem:
                problems.append(f"Block {index} ({TYPE_LABELS.get(block.get('type'), block.get('type'))}): {problem}")
                break
    from app.services.program_import import ImportResult, _check_question_keys, missing_media

    for index, block in enumerate(raw, start=1):
        if block.get("type") in ("quiz", "knowledgeCheck"):
            keys = ImportResult()
            _check_question_keys(block.get("questions"), f"Block {index} ({TYPE_LABELS.get(block['type'])})", keys)
            problems += [f"{e['path']}: {e['message']}" for e in keys.errors]
    for index, problem in missing_media(raw):
        problems.append(f"Block {index} ({TYPE_LABELS.get(raw[index - 1].get('type'), 'block')}): {problem}")
    blocks = sanitize_content_blocks(raw)
    for index, (before, after) in enumerate(zip(raw, blocks), start=1):
        if before.get("type") == "video" and not after.get("provider"):
            problems.append(f"Block {index} (Video): use a YouTube, Vimeo, Wistia or Loom link (a full https:// URL).")
        if before.get("type") == "furtherReading" and len(after.get("links") or []) < len(before.get("links") or []):
            report.notice(f"Block {index} (Further reading): links without a label or a safe URL were left out.")
    if not blocks and not errors:
        errors.append("Nothing to import: no supported content was found.")
    return {
        "ok": not errors and not problems,
        "errors": errors,
        "problems": problems,
        "title": parsed["title"],
        "blocks": blocks if not errors else [],
        "stats": block_stats(blocks),
        "unsupported": report.unsupported,
        "notices": report.notices,
    }


def _strings_of(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings_of(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings_of(v)


# --- export -----------------------------------------------------------------

def _md_inline(value):
    """The sanitiser's limited HTML -> Markdown."""
    text = value or ""
    text = re.sub(r"<br\s*/?>", "  \n", text, flags=re.I)
    text = re.sub(r"<a\s+[^>]*href=\"([^\"]*)\"[^>]*>(.*?)</a>", lambda m: f"[{m.group(2)}]({html.unescape(m.group(1))})",
                  text, flags=re.I | re.S)
    text = re.sub(r"</?(strong|b)>", "**", text, flags=re.I)
    text = re.sub(r"</?(em|i)>", "*", text, flags=re.I)
    text = re.sub(r"</?u>", "", text, flags=re.I)
    text = _HTML_TAG_RE.sub("", text)
    return html.unescape(text).strip()


def _strip_answers(block):
    def clean(questions):
        out = []
        for q in questions or []:
            q = {k: v for k, v in q.items() if k != "explanation"}
            q["options"] = [{k: v for k, v in o.items() if k != "correct"} for o in q.get("options") or []]
            out.append(q)
        return out

    block = dict(block)
    if "questions" in block and block.get("type") in ("quiz", "knowledgeCheck"):
        block["questions"] = clean(block["questions"])
    return block


def blocks_to_markdown(blocks, include_answers=False):
    """-> {"markdown", "notes"}. Blocks with no Markdown form are written as
    ```wsf-block JSON (re-importable); images are listed as notes."""
    out, notes = [], []
    list_starts = resolve_list_starts(blocks or [])
    for index, block in enumerate(blocks or [], start=1):
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind == "heading":
            out.append("#" * min(max(int(block.get("level") or 2), 2), 4) + " " + (block.get("text") or ""))
        elif kind == "paragraph":
            out.append(_md_inline(block.get("text")))
        elif kind == "list":
            ordered = block.get("style") == "number"
            # The numbers readers see (the shared rule in content_blocks.
            # resolve_list_starts): a "Continue previous" list is written
            # from its resolved number, so it re-imports at that number.
            start = list_starts[index - 1] or 1
            items = [_md_inline(t) for t in block.get("items") or [] if visible_text(t)]
            out.append("\n".join(f"{start + n}. {t}" if ordered else f"- {t}" for n, t in enumerate(items)))
            if ordered and block.get("numberingMode") == "continue" and start != 1:
                notes.append(f"Block {index}: a numbered list that continues the previous list is exported from "
                             f"{start}; Markdown has no \"continue\" setting, so it re-imports as \"Start at {start}\".")
        elif kind == "blockquote":
            lines = [f"> {ln}" if ln else ">" for ln in _md_inline(block.get("text")).split("\n")]
            if block.get("attribution"):
                lines.append(f"> — {block['attribution']}")
            out.append("\n".join(lines))
        elif kind == "pullquote":
            out.append(f":::pullquote {block.get('attribution') or ''}".rstrip() + f"\n{_md_inline(block.get('text'))}\n:::")
        elif kind == "highlight":
            body = _md_inline(block.get("text"))
            items = [f"- {_md_inline(t)}" for t in block.get("items") or [] if visible_text(t)]
            if block.get("listStyle") == "number" and items:
                notes.append(f"Block {index}: a Callout's numbered list is exported as bullets.")
            out.append("\n".join([f":::callout {block.get('title') or ''}".rstrip(), *(x for x in [body] if x), *items, ":::"]))
        elif kind == "divider":
            out.append("---")
        elif kind == "image":
            notes.append(f"Block {index}: image \"{block.get('alt') or 'no alt text'}\" is not exported; images stay in the "
                         "media library.")
            out.append(f"<!-- Image: {(block.get('alt') or 'no alt text').replace('--', '-')} -->")
        elif kind in _LIST_CONTAINERS:
            field = _LIST_CONTAINERS[kind]
            name = {"keyTakeaways": "keyTakeaways", "checklist": "checklist", "reflection": "reflection"}[kind]
            items = [f"- {_md_inline(t)}" for t in block.get(field) or [] if visible_text(t)]
            out.append("\n".join([f":::{name} {block.get('title') or ''}".rstrip(), *items, ":::"]))
        elif kind in _TEXT_CONTAINERS:
            out.append(f":::{kind} {block.get('title') or ''}".rstrip() + f"\n{_md_inline(block.get('text'))}\n:::")
        elif kind == "caseStudy":
            items = [f"- {q}" for q in block.get("questions") or [] if q]
            out.append("\n".join([f":::caseStudy {block.get('title') or ''}".rstrip(), _md_inline(block.get("text")), *(
                [""] + items if items else []), ":::"]))
        else:
            data = block if include_answers else _strip_answers(block)
            if kind in ("quiz", "knowledgeCheck") and not include_answers:
                notes.append(f"Block {index} ({TYPE_LABELS.get(kind, kind)}): exported without correct answers or "
                             "explanations.")
            if kind == "material" or (kind == "audio" and block.get("source") == "upload"):
                notes.append(f"Block {index} ({TYPE_LABELS.get(kind, kind)}): refers to a file uploaded to this course; "
                             "in another course it becomes a placeholder.")
            out.append("```wsf-block\n" + json.dumps(data, indent=2, ensure_ascii=False) + "\n```")
    return {"markdown": "\n\n".join(x for x in out if x is not None).strip() + "\n", "notes": notes}
