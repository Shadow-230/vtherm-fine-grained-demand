"""The zones' own regulators and actuators: what VT's thermostat (a TPI formula, from its
documented behaviour) and a simple PI (an own implementation of Åström & Murray's back-calculation,
eq. (10.16), standing in for SmartPI) do, and how a valve or a relay follows them.

Nothing here is VT's or SmartPI's code: the TPI formula and the on-time rule are the documented
ones; the PI is the textbook one with the deadband and the optional hold the plan names.
"""

from __future__ import annotations

import math
from collections import defaultdict, deque
from dataclasses import dataclass, replace

from .model import (
    Actuator,
    Algorithm,
    Device,
    Emitter,
    House,
    PiSettings,
    Pulse,
    SimConfigError,
    TpiSettings,
    Weather,
    Zone,
    design_output_w,
    flow_fraction,
    steady_output_w,
)


def tpi_percent(setpoint_c: float, room_c: float, outdoor_c: float, s: TpiSettings) -> float:
    """VT's TPI: coef_int × (set − room) + coef_ext × (set − outdoor), clamped to 0–1 and capped by
    ``max_on_percent``. A NaN raises ``ValueError``."""
    for value in (setpoint_c, room_c, outdoor_c):
        if math.isnan(value):
            raise ValueError(f"TPI input is NaN: {setpoint_c!r}, {room_c!r}, {outdoor_c!r}")
    raw = s.coef_int * (setpoint_c - room_c) + s.coef_ext * (setpoint_c - outdoor_c)
    percent = max(0.0, min(1.0, raw))
    if s.max_on_percent is not None:
        percent = min(percent, s.max_on_percent)
    return percent


def on_time_s(percent: float, cycle_s: float, min_on_s: float) -> float:
    """A switch's ON time in a cycle, as VT's scheduler documents it: the duration under the
    minimum (after rounding) is dropped, one accepted but under the minimum is raised to it, and
    the result is cut to whole seconds."""
    duration = percent * cycle_s
    if round(duration) < min_on_s:
        return 0.0
    return float(int(min(max(duration, min_on_s), cycle_s)))


def valve_command(demand: float, threshold: float) -> float:
    """What VT commands a valve: the demand in whole percent, closed under its opening threshold."""
    percent = round(demand * 100.0)
    if percent <= 0 or percent / 100.0 < threshold:
        return 0.0
    return percent / 100.0


@dataclass(slots=True)
class PiState:
    integral: float = 0.0


def pi_step(
    state: PiState,
    s: PiSettings,
    setpoint_c: float,
    room_c: float,
    dt_s: float,
    heating_available: bool,
) -> float:
    """One reading of the PI: the demand 0–1, the integral updated with back-calculation; frozen
    while the boiler is not called when ``s.hold`` is set. A NaN raises ``ValueError``."""
    if math.isnan(setpoint_c) or math.isnan(room_c) or math.isnan(dt_s):
        raise ValueError(f"PI input is NaN: {setpoint_c!r}, {room_c!r}, {dt_s!r}")
    error = setpoint_c - room_c
    raw = s.kp * error + state.integral
    output = max(0.0, min(1.0, raw))
    if s.hold and not heating_available:
        return output
    speed = s.deadband_speed if abs(error) <= s.deadband_k else 1.0
    state.integral += (s.kp / s.ti_s) * dt_s * error * speed + (dt_s / s.tt_s) * (output - raw)
    return output


def actuator_step(
    position: float,
    command: float,
    actuator: Actuator,
    travel_s: float,
    history: deque[tuple[float, float]],
    t_s: float,
    dt_s: float,
    dead_s: float = 0.0,
) -> float:
    """The actuator's flow position after the step (the share of the flow its valve passes).

    A TRV moves 1 / ``travel_s`` per second toward the command; a direct one follows at once.
    A thermal (wax) actuator keeps a state h in [0, 1] that rises by dt / (``dead_s`` +
    ``travel_s``) while the relay powers it (a command over 0) and falls by the same while not;
    it passes max(0, (h - d) / (1 - d)) of the flow, d = ``dead_s`` / (``dead_s`` + ``travel_s``),
    so a pulse shorter than ``dead_s`` passes none. The state h lives in ``history`` (one entry,
    ``(t_s, h)``): the first step starts from ``position`` taken as the flow position: a closed
    actuator (``position`` 0 or less) starts cold, h = 0, an open one at h = d + (1 - d) *
    position. ``t_s`` is otherwise unused."""
    if actuator is Actuator.DIRECT:
        return command
    if actuator is Actuator.TRV:
        move = dt_s / travel_s
        return (
            min(command, position + move) if command > position else max(command, position - move)
        )
    total = dead_s + travel_s
    share = dead_s / total
    if history:
        state = history[-1][1]
    else:
        state = share + (1.0 - share) * position if position > 0.0 else 0.0
    state = min(1.0, state + dt_s / total) if command > 0.0 else max(0.0, state - dt_s / total)
    history.clear()
    history.append((t_s + dt_s, state))
    return max(0.0, (state - share) / (1.0 - share))


# --- tuning -------------------------------------------------------------------------------


def _mean_pulses(pulses: tuple[Pulse, ...]) -> float:
    return sum(pulse.value * pulse.length_h / 24.0 for pulse in pulses)


def _zone_emitters(house: House, zone: Zone) -> list[Emitter]:
    names = set(zone.emitters)
    return [emitter for emitter in house.emitters if emitter.name in names]


def _zone_heat(house: House, zone: Zone, room_c: float, f_zone: float) -> float:
    """A zone's output at a flow fraction (``f_zone`` per emitter, a stuck one passes none)."""
    total = 0.0
    for emitter in _zone_emitters(house, zone):
        fraction = 0.0 if emitter.stuck else f_zone
        total += steady_output_w(emitter, fraction, room_c, house.boiler.flow_c)
    return total


def _flow_of_command(zone: Zone, command: float) -> float:
    """The average flow fraction of a command: a valve's from its cold point, a relay's duty."""
    cold = zone.threshold if zone.device is Device.VALVE else 0.0
    return flow_fraction(command, cold, False)


def _balance_error(
    house: House, space_name: str, temps: dict[str, float], outdoor: float, t_space: float
) -> float:
    """Heat in minus heat out of a space at ``t_space`` with the others' temperatures given, W;
    the space's zones follow their own TPI."""
    space = next(s for s in house.spaces if s.name == space_name)
    balance = space.gains_w + _mean_pulses(space.gain_pulses)
    loss = space.loss_w_k + space.window_w_k + _mean_pulses(space.airings)
    balance -= loss * (t_space - outdoor)
    for coupling in house.couplings:
        if coupling.a == space_name:
            balance -= coupling.h_w_k * (t_space - temps[coupling.b])
        elif coupling.b == space_name:
            balance -= coupling.h_w_k * (t_space - temps[coupling.a])
    for zone in house.zones:
        if zone.space != space_name:
            continue
        percent = tpi_percent(zone.setpoint_c, t_space, outdoor, zone.tpi)
        command = valve_command(percent, zone.threshold) if zone.device is Device.VALVE else percent
        balance += _zone_heat(house, zone, t_space, _flow_of_command(zone, command))
    return balance


def _solve_broken(house: House, space_name: str, temps: dict[str, float], outdoor: float) -> float:
    low, high = -60.0, 80.0
    for _ in range(100):
        mid = 0.5 * (low + high)
        if _balance_error(house, space_name, temps, outdoor, mid) > 0.0:
            low = mid
        else:
            high = mid
    return 0.5 * (low + high)


def _need_w(house: House, space_name: str, temps: dict[str, float], outdoor: float) -> float:
    """The heat a healthy space at its setpoint takes from its emitters, W (daily mean)."""
    space = next(s for s in house.spaces if s.name == space_name)
    t_space = temps[space_name]
    loss = space.loss_w_k + space.window_w_k + _mean_pulses(space.airings)
    need = loss * (t_space - outdoor) - space.gains_w - _mean_pulses(space.gain_pulses)
    for coupling in house.couplings:
        if coupling.a == space_name:
            need += coupling.h_w_k * (t_space - temps[coupling.b])
        elif coupling.b == space_name:
            need += coupling.h_w_k * (t_space - temps[coupling.a])
    return need


def _is_tuned(zone: Zone) -> bool:
    """Whether ``tune_tpi`` sets the zone's coefficient: a healthy TPI zone that did not opt out
    (``target_offset_k`` None keeps its own coefficients)."""
    return zone.algorithm is Algorithm.TPI and not zone.broken and zone.target_offset_k is not None


def tune_tpi(house: House, weather: Weather, offset_k: float = 0.0) -> House:
    """Set each healthy TPI zone's ``coef_ext`` so that, at the weather's mean temperature (or the
    zone's ``tune_outdoor_c``), the zone's own command settles its room at its setpoint minus an
    offset: the zone's ``target_offset_k`` plus ``offset_k`` (0: on the setpoint). A zone whose
    ``target_offset_k`` is None keeps its own coefficients.

    The steady state is solved with healthy spaces at that temperature, spaces of a broken zone at
    their own balance under their TPI, gains and airings at their daily means and the water at the
    boiler's flow temperature (a floor's at its mixing limit). Spaces shared by several zones split
    the need in proportion to the zones' design outputs. A need over a full command raises
    ``SimConfigError``.
    """
    if not math.isfinite(offset_k):
        raise SimConfigError(f"tune_tpi: offset_k = {offset_k!r} — must be a finite number")
    outdoors = sorted(
        {
            weather.mean_c if zone.tune_outdoor_c is None else zone.tune_outdoor_c
            for zone in house.zones
            if _is_tuned(zone)
        }
    )
    tuned: dict[str, Zone] = {}
    for outdoor in outdoors:
        tuned.update(_tune_at(house, weather, outdoor, offset_k))
    return replace(house, zones=tuple(tuned.get(zone.name, zone) for zone in house.zones))


def _tune_at(house: House, weather: Weather, outdoor: float, offset_k: float) -> dict[str, Zone]:
    """The zones solved at one outdoor temperature."""
    for zone in house.zones:
        if zone.broken and zone.algorithm is not Algorithm.TPI:
            raise SimConfigError(
                f"zone '{zone.name}': algorithm = {zone.algorithm!r} — a broken zone is solved "
                "under TPI only"
            )
    setpoint_of: dict[str, float] = {}
    offset_of: dict[str, float] = {}
    for zone in reversed(house.zones):
        setpoint_of[zone.space] = zone.setpoint_c
        if zone.target_offset_k is not None and _is_tuned(zone):
            offset_of[zone.space] = zone.target_offset_k + offset_k
    temps = {
        space.name: setpoint_of.get(space.name, 21.0) - offset_of.get(space.name, 0.0)
        for space in house.spaces
    }
    broken = [
        space.name
        for space in house.spaces
        if any(zone.broken and zone.space == space.name for zone in house.zones)
    ]
    for name in broken:
        temps[name] = 0.5 * (setpoint_of.get(name, 21.0) + outdoor)
    for _ in range(500):
        change = 0.0
        for name in broken:
            new = _solve_broken(house, name, temps, outdoor)
            change = max(change, abs(new - temps[name]))
            temps[name] = new
        if change < 1e-6:
            break
    else:
        raise SimConfigError(f"house '{house.name}': tuning — the broken spaces did not converge")

    tuned: dict[str, Zone] = {}
    by_space: dict[str, list[Zone]] = defaultdict(list)
    for zone in house.zones:
        by_space[zone.space].append(zone)
    for space_name, zones in by_space.items():
        if space_name in broken:
            continue
        need = _need_w(house, space_name, temps, outdoor)
        capacity = {
            zone.name: sum(
                0.0 if emitter.stuck else design_output_w(emitter, house.boiler)
                for emitter in _zone_emitters(house, zone)
            )
            for zone in zones
        }
        total = sum(capacity.values())
        for zone in zones:
            own = weather.mean_c if zone.tune_outdoor_c is None else zone.tune_outdoor_c
            if not _is_tuned(zone) or own != outdoor:
                continue
            share = need * capacity[zone.name] / total if total > 0.0 else 0.0
            tuned[zone.name] = _tune_zone(
                house, zone, share, capacity[zone.name], temps, outdoor, offset_of[space_name]
            )
    return tuned


def _tune_zone(
    house: House,
    zone: Zone,
    need_w: float,
    capacity_w: float,
    temps: dict[str, float],
    outdoor: float,
    offset: float,
) -> Zone:
    room = temps[zone.space]
    if need_w <= 0.0:
        command = 0.0
    else:
        if need_w > capacity_w + 1e-9:
            raise SimConfigError(
                f"zone '{zone.name}': need = {need_w:.0f} W — over what its emitter gives "
                f"({capacity_w:.0f} W): a command over 1 would be needed"
            )
        low, high = 0.0, 1.0
        for _ in range(80):
            mid = 0.5 * (low + high)
            if _zone_heat(house, zone, room, mid) < need_w:
                low = mid
            else:
                high = mid
        fraction = 0.5 * (low + high)
        if zone.device is Device.VALVE:
            command = zone.threshold + fraction * (1.0 - zone.threshold)
        else:
            command = fraction
    cap = zone.tpi.max_on_percent
    if cap is not None and command > cap + 1e-9:
        raise SimConfigError(
            f"zone '{zone.name}': max_on_percent = {cap!r} — under the command {command:.3f} "
            "the setpoint needs"
        )
    lift = zone.setpoint_c - outdoor
    # the room settles at setpoint − offset: command = coef_int × offset + coef_ext × lift
    command -= zone.tpi.coef_int * offset
    if command < -1e-9:
        raise SimConfigError(
            f"zone '{zone.name}': target_offset_k = {offset!r} — the proportional term alone "
            f"({zone.tpi.coef_int * offset:.3f}) exceeds the command that holds the room "
            f"({command + zone.tpi.coef_int * offset:.3f}): coef_ext would be negative"
        )
    if command <= 0.0:
        coef_ext = 0.0
    elif lift <= 0.0:
        raise SimConfigError(
            f"zone '{zone.name}': setpoint_c = {zone.setpoint_c!r} — not above the mean outdoor "
            f"temperature {outdoor!r}, yet heat is needed"
        )
    else:
        coef_ext = command / lift
    return replace(zone, tpi=replace(zone.tpi, coef_ext=coef_ext))
