"""A rogue zone (Guideline 36's term): one that asks for heat more than 70 % of an hour is
flagged."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import pytest

from custom_components.vtherm_fine_grained_demand.core.params import HouseParams
from custom_components.vtherm_fine_grained_demand.core.rogue import (
    RogueState,
    is_rogue,
    observe,
    share,
)

P = HouseParams()
HOUR = 3600.0


def feed(samples: list[tuple[float, object]], window: float = HOUR) -> RogueState:
    state = RogueState()
    for now, requesting in samples:
        state = observe(state, requesting, now, window)
    return state


def minutes(pattern: list[tuple[int, bool]]) -> list[tuple[float, object]]:
    """(minutes, requesting) runs as one sample a minute."""
    out: list[tuple[float, object]] = []
    t = 0
    for length, requesting in pattern:
        for _ in range(length):
            out.append((t * 60.0, requesting))
            t += 1
    out.append((t * 60.0, False))
    return out


def test_less_than_a_window_of_history_judges_nothing() -> None:
    state = feed(minutes([(59, True)]))
    assert share(state, 59 * 60.0, HOUR) is None
    assert not is_rogue(state, 59 * 60.0, P)


@pytest.mark.parametrize(("asking", "rogue"), [(42, False), (43, True), (60, True), (0, False)])
def test_a_zone_asking_more_than_70_percent_of_the_hour_is_flagged(
    asking: int, rogue: bool
) -> None:
    state = feed(minutes([(asking, True), (60 - asking, False)]))
    assert share(state, HOUR, HOUR) == pytest.approx(asking / 60)
    assert is_rogue(state, HOUR, P) is rogue


def test_only_the_last_window_counts() -> None:
    state = feed(minutes([(60, True), (60, False)]))
    assert share(state, 2 * HOUR, HOUR) == pytest.approx(0.0)


def test_the_request_still_open_counts_up_to_now() -> None:
    state = feed([(0.0, True)])
    assert share(state, HOUR, HOUR) == pytest.approx(1.0)


def test_the_history_stays_small() -> None:
    """Alternating every minute for a day keeps one window of spans, not a day's."""
    state = feed([(m * 60.0, m % 2 == 0) for m in range(24 * 60)])
    assert len(state.spans) <= 31


@pytest.mark.parametrize("requesting", [None, 1, "on", math.nan])
def test_a_wrongly_typed_request_counts_as_none(requesting: Any) -> None:
    state = feed(minutes([(60, requesting)]))
    assert share(state, HOUR, HOUR) == pytest.approx(0.0)


@pytest.mark.parametrize("now", [math.nan, math.inf, "0", None])
def test_no_usable_clock_starts_the_history_again(now: Any) -> None:
    state = feed(minutes([(60, True)]))
    assert observe(state, True, now, HOUR) == RogueState()


def test_a_clock_that_goes_back_starts_the_history_again() -> None:
    state = feed(minutes([(60, True)]))
    again = observe(state, True, 10.0, HOUR)
    assert again == RogueState(started=10.0, last=10.0, requesting=True)
    assert share(again, 10.0 + HOUR - 1, HOUR) is None


def test_wrong_parameters_flag_nothing() -> None:
    state = feed(minutes([(60, True)]))
    assert not is_rogue(state, HOUR, replace(P, rogue_share=2.0))
    assert share(state, math.nan, HOUR) is None
