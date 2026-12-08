from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional

G_ACCEL = 9.80665
DEDUCTION_KEYS = ("harsh_braking", "sharp_cornering", "speeding", "impact")


def effective_speed_limit_kmh(speed_limit_mps: float) -> float:
    """Allow +4 km/h tolerance on lower limits, and 85 km/h cap on highways."""
    limit_kmh = max(0.0, speed_limit_mps * 3.6)
    if limit_kmh == 0.0 or limit_kmh >= 80.0:
        return 85.0
    return limit_kmh + 4.0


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
    score: float
    distance_km: float
    current_streak_seconds: float
    current_streak_km: float
    longest_clean_streak_seconds: float
    longest_clean_streak_km: float
    events_count: int
    timeline_count: int
    deductions: Dict[str, Dict[str, float]]


class SmoothDriveScorer:
    """High-sensitivity G-force & Smooth Drive tracker with gentle deductions."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.active: bool = False
        self.manual_paused: bool = False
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
        self._cooldowns: Dict[str, float] = {k: -999.0 for k in DEDUCTION_KEYS}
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
        """Roll back trip state by up to `seconds` (for Load Save recovery)."""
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
        self.score = chosen.score
        self.distance_km = chosen.distance_km
        self.current_streak_seconds = chosen.current_streak_seconds
        self.current_streak_km = chosen.current_streak_km
        self.longest_clean_streak_seconds = chosen.longest_clean_streak_seconds
        self.longest_clean_streak_km = chosen.longest_clean_streak_km
        self.events = self.events[: chosen.events_count]
        self.timeline = self.timeline[: chosen.timeline_count]
        self.deductions = copy.deepcopy(chosen.deductions)
        self._snapshots = [s for s in self._snapshots if s.elapsed_seconds <= chosen.elapsed_seconds]
        self._last_timeline_sec = self.timeline[-1]["minute"] * 60.0 if self.timeline else 0.0
        self._last_snapshot_sec = chosen.elapsed_seconds
        self._speeding_streak_sec = 0.0
        self._cooldowns = {k: -999.0 for k in DEDUCTION_KEYS}
        self._last_speed_kmh = None
        self._last_odometer_km = None
        self._last_truck_damage = None
        self._last_trailer_damage = None
        return True

    def step(self, sample: TelemetrySample, dt: float) -> Optional[dict]:
        """Advance scorer by `dt` seconds. Returns latest event if one occurred."""
        if not self.active or self.manual_paused or sample.game_paused or dt <= 0:
            return None

        self._sync_metadata(sample)
        dt = min(dt, 2.0)

        speed_kmh = abs(sample.speed_mps) * 3.6
        eff_limit_kmh = effective_speed_limit_kmh(sample.speed_limit_mps)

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

        if speed_kmh >= 5.0:
            self.current_streak_seconds += dt
            self.current_streak_km += step_km
            if self.current_streak_seconds > self.longest_clean_streak_seconds:
                self.longest_clean_streak_seconds = self.current_streak_seconds
                self.longest_clean_streak_km = self.current_streak_km

        occurred_event: Optional[dict] = None

        # 1. Impact / Bump (high G-force sensitivity, gentle score deduction)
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
        total_g = (
            (sample.acc_x_mps2**2 + sample.acc_y_mps2**2 + sample.acc_z_mps2**2) ** 0.5
        ) / G_ACCEL
        max_dmg_delta = max(truck_dmg_delta, trailer_dmg_delta)

        if (max_dmg_delta >= 0.0003 or total_g >= 0.75) and self._can_trigger("impact", 3.0):
            penalty = min(
                2.5,
                max(0.8, round(0.8 + max_dmg_delta * 50.0 + max(0.0, total_g - 0.75) * 1.0, 1)),
            )
            detail = (
                f"Damage +{max_dmg_delta * 100:.1f}%"
                if max_dmg_delta >= 0.0003
                else f"Jolt {total_g:.2f} G"
            )
            occurred_event = self._record_event(
                "impact", penalty, speed_kmh, max(max_dmg_delta, total_g), detail
            )

        # 2. Hard Braking (high G sensitivity >= 0.20 G, gentle penalty 0.3 - 1.2%)
        decel_mps2 = max(0.0, sample.acc_z_mps2)
        if self._last_speed_kmh is not None:
            implied_decel = max(0.0, (self._last_speed_kmh - speed_kmh) / 3.6 / dt)
            decel_mps2 = max(decel_mps2, implied_decel)
        decel_g = decel_mps2 / G_ACCEL

        if (
            decel_g >= 0.20
            and speed_kmh >= 8.0
            and self._last_speed_kmh is not None
            and (self._last_speed_kmh - speed_kmh) >= 2.0
            and self._can_trigger("harsh_braking", 3.0)
        ):
            penalty = min(1.2, max(0.3, round(0.3 + (decel_g - 0.20) * 2.0, 1)))
            detail = f"{int(round(self._last_speed_kmh))} -> {int(round(speed_kmh))} km/h ({decel_g:.2f} G)"
            occurred_event = self._record_event("harsh_braking", penalty, speed_kmh, decel_g, detail)

        # 3. Sharp Turn (high lateral G sensitivity >= 0.18 G, gentle penalty 0.2 - 1.0%)
        lat_g = abs(sample.acc_x_mps2) / G_ACCEL
        if lat_g >= 0.18 and speed_kmh >= 15.0 and self._can_trigger("sharp_cornering", 3.0):
            penalty = min(1.0, max(0.2, round(0.2 + (lat_g - 0.18) * 2.0, 1)))
            detail = f"{lat_g:.2f} G turn @ {int(round(speed_kmh))} km/h"
            occurred_event = self._record_event("sharp_cornering", penalty, speed_kmh, lat_g, detail)

        # 4. Speeding (> 85 km/h on highways or > limit + 4 km/h on lower roads, after 5s)
        if speed_kmh > eff_limit_kmh:
            self._speeding_streak_sec += dt
            if self._speeding_streak_sec >= 5.0 and self._can_trigger("speeding", 10.0):
                excess = speed_kmh - eff_limit_kmh
                penalty = min(1.0, max(0.3, round(0.3 + excess * 0.04, 1)))
                shown_limit = int(round(max(0.0, sample.speed_limit_mps * 3.6))) or 85
                detail = f"{int(round(speed_kmh))} / {shown_limit} km/h"
                occurred_event = self._record_event("speeding", penalty, speed_kmh, excess, detail)
        else:
            self._speeding_streak_sec = 0.0

        self._last_speed_kmh = speed_kmh
        self._last_truck_damage = sample.truck_damage
        self._last_trailer_damage = sample.trailer_damage

        if occurred_event is not None or (self.elapsed_seconds - self._last_timeline_sec) >= 15.0:
            self.timeline.append(
                {
                    "minute": round(self.elapsed_seconds / 60.0, 2),
                    "score": round(self.score, 1),
                    "speed_kmh": round(speed_kmh, 1),
                }
            )
            self._last_timeline_sec = self.elapsed_seconds

        if (self.elapsed_seconds - self._last_snapshot_sec) >= 10.0:
            self._save_snapshot()
            self._last_snapshot_sec = self.elapsed_seconds

        return occurred_event

    def build_report(self) -> dict:
        if not self.timeline or self.timeline[-1]["minute"] < round(self.elapsed_seconds / 60.0, 2):
            self.timeline.append(
                {
                    "minute": round(self.elapsed_seconds / 60.0, 2),
                    "score": round(self.score, 1),
                    "speed_kmh": 0.0,
                }
            )

        worst_moment = None
        if self.events:
            worst = max(self.events, key=lambda e: e["deduction"])
            worst_moment = {
                "minute": worst["minute"],
                "type": worst["type"],
                "deduction": worst["deduction"],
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
            "final_score": round(self.score, 1),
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
            "events": self.events,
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

    def _can_trigger(self, event_type: str, cooldown_sec: float) -> bool:
        return (self.elapsed_seconds - self._cooldowns[event_type]) >= cooldown_sec

    def _record_event(
        self,
        event_type: str,
        deduction: float,
        speed_kmh: float,
        value: float,
        detail: str,
    ) -> dict:
        self._cooldowns[event_type] = self.elapsed_seconds
        self.score = max(0.0, round(self.score - deduction, 1))
        self.deductions[event_type]["count"] += 1
        self.deductions[event_type]["points"] = round(
            self.deductions[event_type]["points"] + deduction, 1
        )

        self.current_streak_seconds = 0.0
        self.current_streak_km = 0.0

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
        return ev

    def _save_snapshot(self) -> None:
        snap = TripSnapshot(
            elapsed_seconds=self.elapsed_seconds,
            score=self.score,
            distance_km=self.distance_km,
            current_streak_seconds=self.current_streak_seconds,
            current_streak_km=self.current_streak_km,
            longest_clean_streak_seconds=self.longest_clean_streak_seconds,
            longest_clean_streak_km=self.longest_clean_streak_km,
            events_count=len(self.events),
            timeline_count=len(self.timeline),
            deductions=copy.deepcopy(self.deductions),
        )
        self._snapshots.append(snap)
        if len(self._snapshots) > 20:
            self._snapshots.pop(0)
