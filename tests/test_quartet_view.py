"""The offline explorer must treat model-produced text and data as inert."""

import base64
import hashlib
import json
import re
from html.parser import HTMLParser

from quartet import view


def test_inert_payload_and_offline_policy():
    data = {"sources": {"a": "</script><img src=x onerror=onclick()> & Δ"}, "n": None}
    html = view.page(data)
    payload = html.split('<script id="data" type="application/json">')[1].split("</script>")[0]
    assert json.loads(payload) == data
    assert all(c not in payload for c in "<>&")
    script = html.split("<script>")[1].split("</script>")[0]
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'sha256-{sha}'" in html and "default-src 'none'" in html
    assert all(s not in script for s in (".innerHTML", "fetch(", "eval(", "new Function("))


def test_unique_sections_references_and_toggles():
    ids = set()
    targets = set()
    modes = set()

    class Document(HTMLParser):
        def handle_starttag(self, tag, attrs):
            m = dict(attrs)
            if "id" in m:
                assert m["id"] not in ids
                ids.add(m["id"])
            if tag == "label":
                targets.add(m["for"])
            if "data-basis" in m:
                modes.add(m["data-basis"])
            if tag == "a" and m["href"].startswith("#"):
                targets.add(m["href"][1:])

    html = view.page({})
    Document().feed(html)
    assert targets <= ids
    assert set(re.findall(r'\$\("([a-z-]+)"\)', html)) <= ids
    assert modes == {"primary", "secondary"}
