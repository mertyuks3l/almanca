"""Counts days in a row with a finished lesson."""

from datetime import date, timedelta

ONE_DAY = timedelta(days=1)


def streak(days: set[date], today: date) -> tuple[int, int]:
    """(current, longest). Today doesn't break the streak while the lesson
    can still be done."""
    longest = run = 0
    previous = None
    for day in sorted(days):
        run = run + 1 if previous == day - ONE_DAY else 1
        longest = max(longest, run)
        previous = day
    current = 0
    day = today if today in days else today - ONE_DAY
    while day in days:
        current += 1
        day -= ONE_DAY
    return current, longest
