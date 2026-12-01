"""ייבוא ממאנדיי — עמודת Last Updated מגיעה בשעה של ישראל, לא ב-UTC.

monday hands "Last Updated" and "Creation Log" over as text in UTC with the
zone written after it — "2024-12-04 14:49:37 UTC" — while its own screen shows
that moment on the reader's clock: 4:49 PM. Copied across verbatim, board
6240227989 showed every update two hours early (three in summer), with
"UTC" thrown to the front of the cell by the right-to-left layout.

What is pinned: such a moment is written on the Israel clock in the app's
day-first spelling, summer time included; a text that is not exactly a UTC
moment is left as it was written.
"""
import import_monday as im


def _cell(text, ctype="text"):
    return im._cell_value({"id": "last_updated", "text": text, "value": None},
                          ctype, {}, {}, {})


def test_a_winter_moment_is_two_hours_ahead_as_monday_shows_it():
    assert _cell("2024-12-04 14:49:37 UTC") == "04/12/2024 16:49"


def test_a_summer_moment_is_three_hours_ahead():
    assert _cell("2024-07-01 10:00:00 UTC") == "01/07/2024 13:00"


def test_a_moment_past_midnight_lands_on_the_next_day():
    assert _cell("2024-11-20 23:30:00 UTC") == "21/11/2024 01:30"


def test_text_that_is_not_a_utc_moment_is_left_as_written():
    assert _cell("פגישה ב-14:00") == "פגישה ב-14:00"
    assert _cell("2024-12-04") == "2024-12-04"
    assert _cell("לפני 2024-12-04 14:49:37 UTC") == "לפני 2024-12-04 14:49:37 UTC"
