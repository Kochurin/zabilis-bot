import json
from pathlib import Path

import pytest

import content

CASES = json.loads((Path(__file__).parent / "rules_cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("key,text", [(k, t) for k, rows in CASES.items() for t in rows])
def test_refuse(key, text):
    field, kind = key.split("_")
    assert bool(content.refuse(text, field)) == (kind == "bad"), (key, text)


def test_presets_pass_own_rules():
    assert not [s for s in [*content.STAKES, content.HONOR] if content.refuse(s, "stake")]
