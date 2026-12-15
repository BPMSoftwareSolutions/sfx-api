"""The catalogue wire encoding for the reviewed local declarations."""
import json
import re


def stored_bytes(doc):
    # Same compact bytes as the catalogue's storedText for these declarations.
    raw = json.dumps(doc, ensure_ascii=False, separators=(',', ':'))
    stored = re.sub(r"""\\\\|\\"|[\x7f-\uffff'&+<>\x60]""",
                    lambda m: m[0] if m[0] == '\\\\' else '\\u%04X' % ord(m[0][-1]), raw)
    return stored.encode()
