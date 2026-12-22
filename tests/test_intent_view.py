"""The offline review must keep the actual and alternative prompts apart."""

import json

import pytest

from intent import messages, view
from search import logs


def test_embed_plain_text_and_block_untrusted_media():
    source = {"code": "alert(0) </script><style>'& __DATA__\u2028\n# comment"}
    raw = view.encode(source)
    assert json.loads(raw) == source
    assert not any(c in raw for c in "<>&")
    with pytest.raises(ValueError):
        view.encode({"v": float("inf")})
    for name in ("../private", 'onload="1"', "//remote", "bad..path"):
        with pytest.raises(ValueError, match="local movie"):
            view.media({"videos": {"a": {"name": name}}})
    assert 'href="movies/ok-1.mp4"' in view.media({"videos": {"a": {"name": "ok-1"}}})


def test_show_alternative_even_when_it_was_never_sent(monkeypatch):
    texts = {"record": "fact\n", "audit": "measurement\n"}
    monkeypatch.setattr(messages, "blocks", lambda rows: texts)
    msg = {"content": "history" + messages.OPEN + texts["audit"] + messages.END + messages.FOOTER}
    req = {
        "slot": "peg-audit-04",
        "body": {"messages": [msg]},
        "context": {
            "previous": "peg-audit-03",
            "blocks": {k: logs.digest(t) for k, t in texts.items()},
            "tokens": 544,
        },
    }
    block = view.evidence_block(req, [])
    assert block["arm"] == "audit" and block["text"] == texts
    with pytest.raises(ValueError, match="displayed message"):
        view.evidence_block({**req, "slot": "peg-record-04"}, [])
    req["context"]["blocks"]["record"] = "forged"
    with pytest.raises(ValueError, match="both record"):
        view.evidence_block(req, [])
    assert view.evidence_block({"slot": "peg-prefix-01"}, []) is None


def test_mentions_match_visible_source_ids_only():
    from intent import origin

    values = {"kits-local-10", "kits-prefix-05"}
    assert origin.mentions(
        "KITS-LOCAL-10.1 and kits-local-10, kits-prefix-05; kits-local-07", values
    ) == ["kits-local-10", "kits-prefix-05"]
    for s in ("not-kits-prefix-05", "kits-prefix-055", "_kits-local-10", "try a deeper placement"):
        assert not origin.mentions(s, values)
