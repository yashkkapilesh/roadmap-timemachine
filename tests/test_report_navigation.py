from roadmap_timemachine.report.presentation import enhance_html


def test_report_navigation_preserves_csp_and_existing_anchors():
    original = (
        '<html><head><meta http-equiv="Content-Security-Policy" content="s'
        'cript-src none"></head><body><h2 id="evidence">Evidence &amp; dec'
        "isions</h2><h2>Results</h2><table><tr><th>Claim</th></tr></table>"
        "</body></html>"
    )
    result = enhance_html(original)
    assert 'href="#evidence"' in result
    assert 'aria-label="Report sections"' in result
    assert 'scope="col"' in result
    assert "script-src none" in result
    assert "<script" not in result
    assert enhance_html(result) == result


def test_report_navigation_keeps_hostile_heading_text_as_text():
    result = enhance_html(
        "<html><head></head><body><h2>&lt;img src=x onerror=alert(1)&gt;</h2></body></html>"
    )
    assert "<img src=x" not in result
    assert "&lt;img" in result
