"""List blocks: unlimited items, continuous numbering through save/reload,
Markdown round trips and structured JSON. All content is FICTIONAL."""
import pytest

from app.services.content_blocks import resolve_list_starts, sanitize_content_blocks
from app.services.content_markdown import blocks_to_markdown, import_markdown
from app.services.prerender import render_content_blocks
from tests.conftest import auth_headers
from tests.test_article_people_relationships import _editor_payload
from tests.test_article_workflow import author_slug, editor_token  # noqa: F401


def _numbered(n, mode=None, prefix="Fictional item", **kw):
    block = {"type": "list", "style": "number", "items": [f"{prefix} {i}" for i in range(1, n + 1)], **kw}
    if mode:
        block["numberingMode"] = mode
    return block


@pytest.mark.parametrize("n", [100, 200, 500])
def test_long_lists_are_never_truncated(n):
    clean = sanitize_content_blocks([_numbered(n, "restart"), {"type": "list", "style": "bullet", "items": [f"b{i}" for i in range(n)]}])
    assert len(clean[0]["items"]) == n
    assert len(clean[1]["items"]) == n
    html = render_content_blocks(clean)
    assert html.count("<li") == 2 * n
    assert f"Fictional item {n}" in html


def test_long_article_list_saves_and_reloads_with_numbering(client, editor_token, author_slug):  # noqa: F811
    h = auth_headers(editor_token)
    content = [
        _numbered(500, "restart"),
        {"type": "paragraph", "text": "Between the lists."},
        {"type": "heading", "level": 2, "text": "Next"},
        _numbered(3, "continue", prefix="Later"),
        _numbered(2, "custom", prefix="Custom", startNumber=25),
        _numbered(2, "continue", prefix="After custom"),
    ]
    res = client.post("/api/v1/articles", json=_editor_payload(author_slug, [], content=content), headers=h)
    assert res.status_code == 201, res.get_json()
    slug = res.get_json()["data"]["slug"]
    stored = client.get(f"/api/v1/articles/{slug}", headers=h).get_json()["data"]["content"]
    assert len(stored[0]["items"]) == 500
    assert stored[3]["numberingMode"] == "continue" and "startNumber" not in stored[3]
    assert stored[4] == {"type": "list", "style": "number", "items": ["Custom 1", "Custom 2"], "numberingMode": "custom", "startNumber": 25}
    assert resolve_list_starts(stored) == [1, None, None, 501, 25, 27]
    html = render_content_blocks(stored)
    assert '<ol start="501"' in html and '<ol start="25"' in html and '<ol start="27"' in html


def test_markdown_import_keeps_an_explicit_start_number():
    result = import_markdown("4. First item\n5. Second item\n6. Third item\n", target="article")
    block = result["blocks"][0]
    assert block["items"] == ["First item", "Second item", "Third item"]
    assert block["numberingMode"] == "custom" and block["startNumber"] == 4


def test_markdown_export_writes_the_resolved_numbers_and_round_trips():
    blocks = sanitize_content_blocks([
        _numbered(3, "restart", prefix="A"),
        {"type": "paragraph", "text": "Explanation."},
        _numbered(3, "continue", prefix="B"),
        {"type": "image", "alt": "x"},
        _numbered(2, "custom", prefix="C", startNumber=100),
    ])
    exported = blocks_to_markdown(blocks)
    markdown, notes = exported["markdown"], exported["notes"]
    assert "1. A 1" in markdown and "3. A 3" in markdown
    assert "4. B 1" in markdown and "6. B 3" in markdown  # not restarted at 1
    assert "100. C 1" in markdown and "101. C 2" in markdown
    assert any("re-imports" in n for n in notes)
    again = import_markdown(markdown, target="article")["blocks"]
    lists = [b for b in again if b.get("type") == "list"]
    assert resolve_list_starts(lists) == [1, 4, 100]


def test_structured_program_import_keeps_numbering_and_long_lists(app):
    from app.services.program_import import validate_document

    content = [_numbered(300, "restart"), {"type": "paragraph", "text": "x"}, _numbered(2, "continue"), _numbered(1, "custom", startNumber=11)]
    doc = {"format": "wsf-program", "version": 1, "program": {"title": "Fictional numbering course"},
           "modules": [{"title": "M1", "lessons": [{"title": "L1", "content": content}]}]}
    with app.app_context():
        result, normalized = validate_document(doc)
    assert not result.errors, result.errors
    lesson = normalized["modules"][0]["lessons"][0]
    imported = lesson["content"]
    assert len(imported[0]["items"]) == 300
    assert imported[2]["numberingMode"] == "continue"
    assert imported[3]["startNumber"] == 11
    assert resolve_list_starts(imported) == [1, None, 301, 11]
