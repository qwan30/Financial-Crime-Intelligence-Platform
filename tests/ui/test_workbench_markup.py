from pathlib import Path

UI_PATH = Path(__file__).parents[2] / "apps" / "case_api" / "static" / "index.html"


def test_workbench_contains_end_to_end_surface_contracts() -> None:
    html = UI_PATH.read_text(encoding="utf-8")
    required_markers = (
        "Assigned cases",
        "Evidence and findings",
        "graph/expand",
        "feedback-timeline",
        "generate-hypothesis",
        "Pin selected edge",
        "Submit for checker review",
        "Open SAR draft",
        "prefers-reduced-motion",
        "aria-live",
    )
    assert all(marker in html for marker in required_markers)
    assert html.count("<script>") == 1
    assert "</html>\n<script>" not in html


def test_workbench_uses_escaped_dynamic_rendering() -> None:
    html = UI_PATH.read_text(encoding="utf-8")
    assert "const esc=" in html
    assert "eval(" not in html
    assert "new Function(" not in html


def test_workbench_dark_theme_keeps_text_contrast_tokens() -> None:
    html = UI_PATH.read_text(encoding="utf-8")
    assert 'html[data-theme="dark"] body{color:var(--text);background:var(--canvas)}' in html
    assert (
        'html[data-theme="dark"]{color-scheme:dark;--canvas:#10151d;--accent:#6e94ff;--accent-dark:#b7c9ff}'
        in html
    )
    assert '<meta name="color-scheme" content="light dark">' in html
    assert 'html[data-theme="light"]{color-scheme:light}' in html
    assert 'html[data-theme="dark"]{color-scheme:dark;' in html
    assert 'role="group" aria-label="Transaction graph nodes"' in html
    assert 'aria-current="step"' in html
