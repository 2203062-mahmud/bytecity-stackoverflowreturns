from datetime import UTC, datetime, timedelta

from app.engine.clock import CityClock

CITY = datetime(2027, 1, 1, 23, 10, tzinfo=UTC)
REAL = datetime(2027, 1, 1, 4, 0, tzinfo=UTC)
CLOCK = CityClock(CITY, REAL, seconds_per_minute=9, ends_at=CITY + timedelta(minutes=60))


def test_nine_real_seconds_are_one_city_minute():
    assert CLOCK.now(REAL + timedelta(seconds=45)) == CITY + timedelta(minutes=5)


def test_the_clock_stops_at_the_end_of_the_run():
    assert CLOCK.now(REAL + timedelta(hours=3)) == CITY + timedelta(minutes=60)


def test_a_late_event_does_not_move_the_clock_back():
    late = CLOCK.observe(CITY + timedelta(minutes=1), REAL + timedelta(seconds=45))
    assert late == CLOCK


def test_an_event_ahead_of_the_clock_corrects_it():
    ahead = CLOCK.observe(CITY + timedelta(minutes=6), REAL + timedelta(seconds=45))
    assert ahead.now(REAL + timedelta(seconds=54)) == CITY + timedelta(minutes=7)


def test_real_seconds_until_a_city_time():
    assert CLOCK.real_seconds_until(CITY + timedelta(minutes=10), REAL) == 90
    assert CLOCK.real_seconds_until(CITY - timedelta(minutes=10), REAL) == 0
