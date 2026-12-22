import json
from datetime import datetime
from pathlib import Path

import pytest

import dates

DATA = json.loads((Path(__file__).parent / "dates.json").read_text(encoding="utf-8"))
NOW = datetime.fromisoformat(DATA["now"])


@pytest.mark.parametrize("mode,text,want", [(m, *row) for m in ("topic", "answer") for row in DATA[m]])
def test_parse(mode, text, want):
    try:
        got = dates.parse(text, NOW, whole=mode == "answer")
    except dates.DateError:
        got = "error"
    assert (got.strftime("%Y-%m-%dT%H:%M") if isinstance(got, datetime) else got) == want


def test_every_day_of_leap_cycle():
    """Обычные фразы не падают и дают будущее в любой день, включая 29 февраля и 31 число."""
    from datetime import timedelta
    day = datetime(2027, 1, 1, 9)
    while day < datetime(2029, 1, 1):
        for text in ("через месяц", "к лету", "до конца месяца", "в начале месяца", "до 31 числа", "зимой", "в пятницу",
                     "до конца года", "до зимы", "в феврале", "к марту", "через полгода", "на выходных", "в середине месяца"):
            assert dates.parse(text, day) > day, (text, day)
        day += timedelta(days=1)


def test_human():
    assert dates.human(datetime(2027, 6, 1, 12)) == "1 июня 2027, вторник, 12:00"
