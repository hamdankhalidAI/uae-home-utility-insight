from html.parser import HTMLParser
from pathlib import Path
import re
from advisor import INSTRUCTIONS

class Page(HTMLParser):
    def __init__(self): super().__init__(); self.ids=[]; self.details=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'id' in a: self.ids.append(a['id'])
        if tag=='details': self.details.append(a)

def test_ui_controls_and_collapsible_sections():
    html=Path(__file__).resolve().parents[1].joinpath('index.html').read_text()
    page=Page(); page.feed(html)
    assert len(page.ids)==len(set(page.ids))
    assert len(page.details)>=6
    assert not any('open' in d for d in page.details)
    refs=set(re.findall(r"\bel\('([^']+)'\)",html))
    assert refs.issubset(set(page.ids))
    assert {'pdf','upload','fields','checks','csv','scenario','makePrototype','weather','getAdvice','adviceResult','statDays','statElectric','statWater','statCharges'}.issubset(set(page.ids))
    assert 'History &amp; context' in html

def test_advice_prompt_requests_short_actionable_answers():
    assert 'one short sentence' in INSTRUCTIONS
    assert 'one concrete action' in INSTRUCTIONS
    assert 'never real household findings' in INSTRUCTIONS

def test_pico_is_bundled_and_linked():
    root=Path(__file__).resolve().parents[1]
    html=root.joinpath('index.html').read_text()
    assert 'href="/static/vendor/pico.min.css"' in html
    assert 'href="/static/app.css"' in html
    css=root.joinpath('static/vendor/pico.min.css').read_text()
    assert 'Pico' in css and len(css)>10000
    assert root.joinpath('static/vendor/PICO-LICENSE.md').is_file()

def test_local_stylesheet_routes_are_restricted():
    import io
    from unittest.mock import Mock
    from app import Handler
    for path in ('/static/vendor/pico.min.css','/static/app.css'):
        handler=Handler.__new__(Handler); handler.path=path; handler.wfile=io.BytesIO()
        handler.send_response=Mock(); handler.send_header=Mock(); handler.end_headers=Mock(); handler.send_error=Mock()
        handler.do_GET()
        handler.send_response.assert_called_once_with(200)
        assert len(handler.wfile.getvalue())>100
    handler=Handler.__new__(Handler); handler.path='/static/../.env'; handler.send_error=Mock(); handler.do_GET()
    handler.send_error.assert_called_once_with(404)

def test_journey_navigation_and_upload_states():
    import shutil, subprocess
    import pytest
    if not shutil.which('node'): pytest.skip('Node.js is needed for the frontend interaction check')
    root=Path(__file__).resolve().parents[1]
    result=subprocess.run(['node','tests/journey_ui_check.js'],cwd=root,text=True,capture_output=True,timeout=10)
    assert result.returncode==0, result.stderr
    assert 'Journey navigation and upload states passed' in result.stdout
