from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

G_ACCEL = 9.80665
DEDUCTION_KEYS = ("harsh_braking", "sharp_cornering", "speeding", "impact")
RECOVERY_DELAY_SECONDS = 180.0
RECOVERY_RATE_PER_SEC = 0.1
DAMAGE_PENALTY = 15.0
SPEEDING_PENALTY_PER_SEC = 2.0


def speed_rule_for_limit(speed_limit_mps: float) -> Tuple[float, float]:
    """Return (allowed_speed_kmh, grace_seconds) for the current road limit."""
    limit_kmh = max(0.0, speed_limit_mps * 3.6)
    if 0.0 < limit_kmh < 80.0:
        return limit_kmh + 4.0, 3.0
    return 85.0, 5.0


def effective_speed_limit_kmh(speed_limit_mps: float) -> float:
    allowed, _ = speed_rule_for_limit(speed_limit_mps)
    return allowed


@dataclass
class TelemetrySample:
    sdk_active: bool = False
    game_paused: bool = False
    engine_enabled: bool = False
    speed_mps: float = 0.0
    speed_limit_mps: float = 0.0
    acc_x_mps2: float = 0.0
    acc_y_mps2: float = 0.0
    acc_z_mps2: float = 0.0
    truck_damage: float = 0.0
    trailer_damage: float = 0.0
    truck_name: str = "ETS2 Truck"
    source_city: str = ""
    destination_city: str = ""
    cargo: str = ""
    odometer_km: float = 0.0
    game_time: int = 0


@dataclass
class TripSnapshot:
    elapsed_seconds: float
    raw_score: float
    distance_km: float
    current_streak_seconds: float
    current_streak_km: float
    longest_clean_streak_seconds: float
    longest_clean_streak_km: float
    time_since_last_issue_sec: float
    events: List[dict]
    timeline_count: int
    deductions: Dict[str, Dict[str, float]]


class SmoothDriveScorer:
    """High-sensitivity G-force & Smooth Drive tracker with instant penalties and 180s recovery."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.active: bool = False
        self.manual_paused: bool = False
        self._raw_score: float = 100.0
        self.score: float = 100.0
        self.elapsed_seconds: float = 0.0
        self.distance_km: float = 0.0

        self.truck_name: str = "ETS2 Truck"
        self.source_city: str = "Origin"
        self.destination_city: str = "Destination"
        self.cargo: str = ""

        self.current_streak_seconds: float = 0.0
        self.current_streak_km: float = 0.0
        self.longest_clean_streak_seconds: float = 0.0
        self.longest_clean_streak_km: float = 0.0
        self.time_since_last_issue_sec: float = 0.0

        self.deductions: Dict[str, Dict[str, float]] = {
            k: {"count": 0, "points": 0.0} for k in DEDUCTION_KEYS
        }
        self.events: List[dict] = []
        self.timeline: List[dict] = []

        self._last_speed_kmh: Optional[float] = None
        self._last_odometer_km: Optional[float] = None
        self._last_truck_damage: Optional[float] = None
        self._last_trailer_damage: Optional[float] = None
        self._last_timeline_sec: float = -999.0
        self._last_snapshot_sec: float = -999.0
        self._speeding_streak_sec: float = 0.0
        self._damage_cooldown_sec: float = -999.0
        self._jolt_cooldown_sec: float = -999.0
        self._last_event_sec: Dict[str, float] = {k: -999.0 for k in DEDUCTION_KEYS}
        self._active_event_idx: Dict[str, Optional[int]] = {k: None for k in DEDUCTION_KEYS}
        self._snapshots: List[TripSnapshot] = []
        self._started_at_iso: Optional[str] = None

    def start_trip(self, sample: TelemetrySample) -> None:
        self.reset()
        self.active = True
        self._started_at_iso = datetime.now(timezone.utc).isoformat()
        self._sync_metadata(sample)
        self._reset_sensor_baselines(sample)
        self.timeline.append({"minute": 0.0, "score": 100.0, "speed_kmh": 0.0})
        self._last_timeline_sec = 0.0
        self._save_snapshot()

    def set_manual_paused(self, paused: bool, sample: Optional[TelemetrySample] = None) -> None:
        self.manual_paused = paused
        self._speeding_streak_sec = 0.0
        if not paused and sample is not None:
            self._reset_sensor_baselines(sample)

    def rewind(self, seconds: float = 30.0) -> bool:
        """Roll back trip state by up to `seconds` (Shift+F8 recovery)."""
        if not self.active or not self._snapshots:
            return False

        target_time = max(0.0, self.elapsed_seconds - seconds)
        chosen = self._snapshots[0]
        for snap in self._snapshots:
            if snap.elapsed_seconds <= target_time:
                chosen = snap
            else:
                break

        self.elapsed_seconds = chosen.elapsed_seconds
        self._raw_score = chosen.raw_score
        self.score = round(chosen.raw_score, 1)
        self.distance_km = chosen.distance_km
        self.current_streak_seconds = chosen.current_streak_seconds
        self.current_streak_km = chosen.current_streak_km
        self.longest_clean_streak_seconds = chosen.longest_clean_streak_seconds
        self.longest_clean_streak_km = chosen.longest_clean_streak_km
        self.time_since_last_issue_sec = chosen.time_since_last_issue_sec
        self.events = copy.deepcopy(chosen.events)
        self.timeline = self.timeline[: chosen.timeline_count]
        self.deductions = copy.deepcopy(chosen.deductions)
        self._snapshots = [s for s in self._snapshots if s.elapsed_seconds <= chosen.elapsed_seconds]
        self._last_timeline_sec = self.timeline[-1]["minute"] * 60.0 if self.timeline else 0.0
        self._last_snapshot_sec = chosen.elapsed_seconds
        self._speeding_streak_sec = 0.0
        self._damage_cooldown_sec = -999.0
        self._jolt_cooldown_sec = -999.0
        self._last_event_sec = {k: -999.0 for k in DEDUCTION_KEYS}
        self._active_event_idx = {k: None for k in DEDUCTION_KEYS}
        self._last_speed_kmh = None
        self._last_odometer_km = None
        self._last_truck_damage = None
        self._last_trailer_damage = None
        return True

    def step(self, sample: TelemetrySample, dt: float) -> Optional[dict]:
        """Advance scorer by `dt` seconds. Returns latest event if a new issue started."""
        if not self.active or self.manual_paused or sample.game_paused or dt <= 0:
            return None

        self._sync_metadata(sample)
        dt = min(dt, 2.0)

        speed_kmh = abs(sample.speed_mps) * 3.6
        allowed_kmh, grace_sec = speed_rule_for_limit(sample.speed_limit_mps)

        if self._last_odometer_km is not None:
            odo_delta = sample.odometer_km - self._last_odometer_km
            if 0.0 <= odo_delta <= 1.0:
                step_km = odo_delta
            else:
                step_km = (speed_kmh / 3600.0) * dt
        else:
            step_km = (speed_kmh / 3600.0) * dt

        self._last_odometer_km = sample.odometer_km
        self.elapsed_seconds += dt
        self.distance_km += step_km

        new_event: Optional[dict] = None
        any_issue = False
        damage_occurred = False

        # 1. Damage: any truck/trailer/cargo damage = immediate 15% penalty
        truck_dmg_delta = (
            max(0.0, sample.truck_damage - self._last_truck_damage)
            if self._last_truck_damage is not None
            else 0.0
        )
        trailer_dmg_delta = (
            max(0.0, sample.trailer_damage - self._last_trailer_damage)
            if self._last_trailer_damage is not None
            else 0.0
        )
        max_dmg_delta = max(truck_dmg_delta, trailer_dmg_delta)

        if max_dmg_delta >= 0.0005 and (self.elapsed_seconds - self._damage_cooldown_sec) >= 2.0:
            self._damage_cooldown_sec = self.elapsed_seconds
            detail = f"Damage +{max_dmg_delta * 100:.1f}%"
            new_event = self._apply_discrete_event(
                "impact", DAMAGE_PENALTY, speed_kmh, max_dmg_delta, detail
            )
            any_issue = True
            damage_occurred = True

        # Severe non-damage G jolt (e.g. curb strike)
        total_g = (
            (sample.acc_x_mps2**2 + sample.acc_y_mps2**2 + sample.acc_z_mps2**2) ** 0.5
        ) / G_ACCEL
        if (
            not damage_occurred
            and total_g >= 0.55
            and speed_kmh >= 8.0
            and (self.elapsed_seconds - self._jolt_cooldown_sec) >= 2.0
        ):
            self._jolt_cooldown_sec = self.elapsed_seconds
            new_event = self._apply_discrete_event(
                "impact", 2.0, speed_kmh, total_g, f"Jolt {total_g:.2f} G"
            )
            any_issue = True

        # 2. High-sensitivity Braking G-Force (immediate deduction, no wait)
        decel_mps2 = max(0.0, sample.acc_z_mps2)
        if self._last_speed_kmh is not None and self._last_speed_kmh > speed_kmh:
            implied_decel = (self._last_speed_kmh - speed_kmh) / 3.6 / dt
            decel_mps2 = max(decel_mps2, implied_decel)
        decel_g = decel_mps2 / G_ACCEL

        if not damage_occurred and decel_g >= 0.12 and speed_kmh >= 6.0:
            rate = min(4.5, max(0.3, (decel_g - 0.12) * 6.0))
            pts = rate * dt
            detail = f"{decel_g:.2f} G braking @ {int(round(speed_kmh))} km/h"
            ev = self._apply_continuous_event("harsh_braking", pts, speed_kmh, decel_g, detail)
            if ev is not None and new_event is None:
                new_event = ev
            any_issue = True

        # 3. High-sensitivity Lateral Cornering G-Force (immediate deduction, no wait)
        lat_g = abs(sample.acc_x_mps2) / G_ACCEL
        if not damage_occurred and lat_g >= 0.11 and speed_kmh >= 10.0:
            rate = min(4.5, max(0.3, (lat_g - 0.11) * 6.5))
            pts = rate * dt
            detail = f"{lat_g:.2f} G turn @ {int(round(speed_kmh))} km/h"
            ev = self._apply_continuous_event("sharp_cornering", pts, speed_kmh, lat_g, detail)
            if ev is not None and new_event is None:
                new_event = ev
            any_issue = True

        # 4. Speeding: >85 after 5s on highways, or >limit+4 after 3s on lower roads; -2%/sec after grace
        if speed_kmh > allowed_kmh:
            self._speeding_streak_sec += dt
            if self._speeding_streak_sec >= grace_sec:
                pts = SPEEDING_PENALTY_PER_SEC * dt
                shown_limit = int(round(max(0.0, sample.speed_limit_mps * 3.6))) or 85
                detail = f"{int(round(speed_kmh))} / {shown_limit} km/h"
                ev = self._apply_continuous_event("speeding", pts, speed_kmh, speed_kmh - allowed_kmh, detail)
                if ev is not None and new_event is None:
                    new_event = ev
                any_issue = True
        else:
            self._speeding_streak_sec = 0.0

        # Streak & 180s clean recovery (+0.1%/sec up to 100%)
        if any_issue:
            self.current_streak_seconds = 0.0
            self.current_streak_km = 0.0
            self.time_since_last_issue_sec = 0.0
        elif speed_kmh >= 5.0:
            self.current_streak_seconds += dt
            self.current_streak_km += step_km
            if self.current_streak_seconds > self.longest_clean_streak_seconds:
                self.longest_clean_streak_seconds = self.current_streak_seconds
                self.longest_clean_streak_km = self.current_streak_km

            self.time_since_last_issue_sec += dt
            if self.time_since_last_issue_sec >= RECOVERY_DELAY_SECONDS and self._raw_score < 100.0:
                self._raw_score = min(100.0, self._raw_score + RECOVERY_RATE_PER_SEC * dt)
                self.score = round(self._raw_score, 1)

        self._last_speed_kmh = speed_kmh
        self._last_truck_damage = sample.truck_damage
        self._last_trailer_damage = sample.trailer_damage

        if new_event is not None or (self.elapsed_seconds - self._last_timeline_sec) >= 15.0:
            self.timeline.append(
                {
                    "minute": round(self.elapsed_seconds / 60.0, 2),
                    "score": round(self._raw_score, 1),
                    "speed_kmh": round(speed_kmh, 1),
                }
            )
            self._last_timeline_sec = self.elapsed_seconds

        if (self.elapsed_seconds - self._last_snapshot_sec) >= 10.0:
            self._save_snapshot()
            self._last_snapshot_sec = self.elapsed_seconds

        return new_event

    def build_report(self) -> dict:
        if not self.timeline or self.timeline[-1]["minute"] < round(self.elapsed_seconds / 60.0, 2):
            self.timeline.append(
                {
                    "minute": round(self.elapsed_seconds / 60.0, 2),
                    "score": round(self._raw_score, 1),
                    "speed_kmh": 0.0,
                }
            )

        worst_moment = None
        if self.events:
            worst = max(self.events, key=lambda e: e["deduction"])
            worst_moment = {
                "minute": worst["minute"],
                "type": worst["type"],
                "deduction": round(worst["deduction"], 1),
                "detail": worst["detail"],
            }

        return {
            "created_at": self._started_at_iso or datetime.now(timezone.utc).isoformat(),
            "truck_name": self.truck_name or "ETS2 Truck",
            "source_city": self.source_city or "Free Roam",
            "destination_city": self.destination_city or "Open Road",
            "cargo": self.cargo,
            "distance_km": round(self.distance_km, 1),
            "duration_seconds": int(round(self.elapsed_seconds)),
            "final_score": round(self._raw_score, 1),
            "longest_clean_streak_seconds": int(round(self.longest_clean_streak_seconds)),
            "longest_clean_streak_km": round(self.longest_clean_streak_km, 1),
            "worst_moment": worst_moment,
            "deductions": {
                k: {
                    "count": int(v["count"]),
                    "points": round(v["points"], 1),
                }
                for k, v in self.deductions.items()
            },
            "timeline": self.timeline,
            "events": [
                {
                    **ev,
                    "deduction": round(ev["deduction"], 1),
                }
                for ev in self.events
            ],
        }

    def _sync_metadata(self, sample: TelemetrySample) -> None:
        if sample.truck_name.strip():
            self.truck_name = sample.truck_name.strip()
        if sample.source_city.strip():
            self.source_city = sample.source_city.strip()
        if sample.destination_city.strip():
            self.destination_city = sample.destination_city.strip()
        if sample.cargo.strip():
            self.cargo = sample.cargo.strip()

    def _reset_sensor_baselines(self, sample: TelemetrySample) -> None:
        self._last_speed_kmh = abs(sample.speed_mps) * 3.6
        self._last_odometer_km = sample.odometer_km
        self._last_truck_damage = sample.truck_damage
        self._last_trailer_damage = sample.trailer_damage

    def _apply_discrete_event(
        self,
        event_type: str,
        deduction: float,
        speed_kmh: float,
        value: float,
        detail: str,
    ) -> dict:
        self._raw_score = max(0.0, self._raw_score - deduction)
        self.score = round(self._raw_score, 1)
        self.deductions[event_type]["count"] += 1
        self.deductions[event_type]["points"] += deduction

        minute = max(0, int(round(self.elapsed_seconds / 60.0)))
        ev = {
            "minute": minute,
            "second": int(round(self.elapsed_seconds)),
            "type": event_type,
            "deduction": round(deduction, 1),
            "speed_kmh": round(speed_kmh, 1),
            "value": round(value, 3),
            "detail": detail,
        }
        self.events.append(ev)
        self._active_event_idx[event_type] = None
        return ev

    def _apply_continuous_event(
        self,
        event_type: str,
        deduction: float,
        speed_kmh: float,
        value: float,
        detail: str,
    ) -> Optional[dict]:
        self._raw_score = max(0.0, self._raw_score - deduction)
        self.score = round(self._raw_score, 1)
        self.deductions[event_type]["points"] += deduction

        active_idx = self._active_event_idx[event_type]
        if (
            active_idx is not None
            and active_idx < len(self.events)
            and (self.elapsed_seconds - self._last_event_sec[event_type]) <= 2.0
        ):
            ev = self.events[active_idx]
            ev["deduction"] = round(ev["deduction"] + deduction, 2)
            if value >= ev["value"]:
                ev["value"] = round(value, 3)
                ev["detail"] = detail
                ev["speed_kmh"] = round(speed_kmh, 1)
            self._last_event_sec[event_type] = self.elapsed_seconds
            return None

        self.deductions[event_type]["count"] += 1
        minute = max(0, int(round(self.elapsed_seconds / 60.0)))
        ev = {
            "minute": minute,
            "second": int(round(self.elapsed_seconds)),
            "type": event_type,
            "deduction": round(deduction, 2),
            "speed_kmh": round(speed_kmh, 1),
            "value": round(value, 3),
            "detail": detail,
        }
        self.events.append(ev)
        self._active_event_idx[event_type] = len(self.events) - 1
        self._last_event_sec[event_type] = self.elapsed_seconds
        return ev

    def _save_snapshot(self) -> None:
        snap = TripSnapshot(
            elapsed_seconds=self.elapsed_seconds,
            raw_score=self._raw_score,
            distance_km=self.distance_km,
            current_streak_seconds=self.current_streak_seconds,
            current_streak_km=self.current_streak_km,
            longest_clean_streak_seconds=self.longest_clean_streak_seconds,
            longest_clean_streak_km=self.longest_clean_streak_km,
            time_since_last_issue_sec=self.time_since_last_issue_sec,
            events=copy.deepcopy(self.events),
            timeline_count=len(self.timeline),
            deductions=copy.deepcopy(self.deductions),
        )
        self._snapshots.append(snap)
        if len(self._snapshots) > 20:
            self._snapshots.pop(0)
