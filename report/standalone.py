"""Embed data in a static offline report without interpreting any program text."""

import base64
import hashlib
import json


def page(template, data):
    if (
        template.count("<script>"),
        template.count("__SCRIPT_HASH__"),
        template.count("__EVIDENCE_JSON__"),
    ) != (1, 1, 1):
        raise ValueError("Expected one viewer script and one embedded evidence payload")
    script = template.split("<script>")[1].split("</script>")[0]
    sha = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    payload = payload.replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
    return template.replace("__SCRIPT_HASH__", sha).replace("__EVIDENCE_JSON__", payload)
