"""Phase 5: paid/sponsored/affiliate links keep rel="sponsored nofollow";
ordinary citations get no commercial label; unknown rel values are dropped."""
from app.services.content_blocks import _clean_inline_html


def test_sponsored_rel_is_kept_and_unknown_rel_is_dropped(app):
    with app.app_context():
        paid = _clean_inline_html('<a href="https://shop.example.com" rel="sponsored nofollow">Buy</a>')
        assert 'rel="sponsored nofollow"' in paid
        plain = _clean_inline_html('<a href="https://news.example.com">Source</a>')
        assert "rel=" not in plain and "sponsored" not in plain
        odd = _clean_inline_html('<a href="https://x.example.com" rel="me evil">X</a>')
        assert "rel=" not in odd and 'href="https://x.example.com"' in odd
        assert "onclick" not in _clean_inline_html('<a href="https://x.example.com" onclick="alert(1)">X</a>')
