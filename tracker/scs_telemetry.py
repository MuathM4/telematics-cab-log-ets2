from __future__ import annotations

from multiprocessing.shared_memory import SharedMemory
from typing import Optional

from scorer import TelemetrySample

try:
    from truck_telemetry.telemetry_version import v1_10, v1_12
except ImportError:  # pragma: no cover
    v1_10 = None
    v1_12 = None


class SCSTelemetryReader:
    """Reads ETS2 Shared Memory (Local\\SCSTelemetry) via truck-telemetry."""

    def __init__(self) -> None:
        self._mem: Optional[SharedMemory] = None
        self._parser = None

    def connect(self) -> bool:
        if self._parser is not None and self._mem is not None:
            return True
        if v1_12 is None:
            return False
        try:
            self._mem = SharedMemory(name="Local\\SCSTelemetry", create=False)
            for version in (v1_12, v1_10):
                if version.is_same_version(self._mem.buf):
                    self._parser = version
                    return True
            rev = v1_12.STRUCT_TELEMETRY_VERSION.unpack_from(self._mem.buf)
            if isinstance(rev, int) and rev >= 12:
                self._parser = v1_12
                return True
            self.close()
            return False
        except FileNotFoundError:
            return False
        except Exception:
            self.close()
            return False

    def close(self) -> None:
        if self._mem is not None:
            try:
                self._mem.close()
            except Exception:
                pass
            self._mem = None
        self._parser = None

    def read(self) -> Optional[TelemetrySample]:
        if not self.connect():
            return None
        try:
            data = self._parser.parse_data(self._mem.buf)
        except Exception:
            self.close()
            return None

        brand = (data.get("truckBrand") or "").strip()
        model = (data.get("truckName") or "").strip()
        truck_full = f"{brand} {model}".strip() or "ETS2 Truck"

        truck_damage = max(
            float(data.get("wearCabin") or 0.0),
            float(data.get("wearChassis") or 0.0),
            float(data.get("wearEngine") or 0.0),
        )
        trailer_list = data.get("trailer") or []
        trailer_damage = float(data.get("cargoDamage") or 0.0)
        if trailer_list and isinstance(trailer_list[0], dict) and trailer_list[0].get("attached"):
            t0 = trailer_list[0]
            trailer_damage = max(
                trailer_damage,
                float(t0.get("cargoDamage") or 0.0),
                float(t0.get("wearChassis") or 0.0),
                float(t0.get("wearBody") or 0.0),
            )

        return TelemetrySample(
            sdk_active=bool(data.get("sdkActive")),
            game_paused=bool(data.get("paused")),
            engine_enabled=bool(data.get("engineEnabled")),
            speed_mps=float(data.get("speed") or 0.0),
            speed_limit_mps=float(data.get("speedLimit") or 0.0),
            acc_x_mps2=float(data.get("accelerationX") or 0.0),
            acc_y_mps2=float(data.get("accelerationY") or 0.0),
            acc_z_mps2=float(data.get("accelerationZ") or 0.0),
            truck_damage=truck_damage,
            trailer_damage=trailer_damage,
            truck_name=truck_full,
            source_city=(data.get("citySrc") or "").strip() or "Free Roam",
            destination_city=(data.get("cityDst") or "").strip() or "Open Road",
            cargo=(data.get("cargo") or "").strip(),
            odometer_km=float(data.get("truckOdometer") or 0.0),
            game_time=int(data.get("time_abs") or 0),
        )
