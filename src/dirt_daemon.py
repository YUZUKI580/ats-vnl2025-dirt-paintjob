#!/usr/bin/env python3
"""
2025 Volvo VNL 玻璃污渍全自动演进守护进程（同时支持「原版 Standard」与「冬季版 Frosty Winter」）。

- 原版 (standard)：里程积灰 -> 雨天开雨刮 >=40s 切换为雨后淡淡水痕态 (rain_washed)；
- 冬季版 (winter)：里程积盐霜与角落薄雪 -> 降雪天开雨刮 >=40s 切换为风雪半融冰碴水痕态 (rain_washed)。
  （只要 --mod-dir 目录名包含 winter，或指定 --edition winter，即自动切换冬季贴图库！）
"""

from __future__ import annotations

import argparse
import ctypes
import json
import struct
import sys
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = Path(__file__).resolve().parent
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import set_dirt_state  # noqa: E402

STATE_JSON = ROOT / "build" / "dirt_state.json"

DEFAULT_KM_LIGHT = 150.0
DEFAULT_KM_MEDIUM = 450.0
DEFAULT_KM_HEAVY = 900.0
DEFAULT_RAIN_WIPER_SEC = 40.0


@dataclass
class TelemetrySample:
    paused: bool
    speed_mps: float
    odometer_km: float
    wipers_on: bool


class TelemetryReader:
    def __init__(self, http_url: str = "http://127.0.0.1:25555/api/ets2/telemetry") -> None:
        self.http_url = http_url
        self._tt = None
        self._shm_handle = None
        self._shm_ptr = None
        try:
            import truck_telemetry  # type: ignore
            truck_telemetry.init()
            self._tt = truck_telemetry
        except Exception:
            self._tt = None

    def _read_win32_shm(self) -> Optional[TelemetrySample]:
        FILE_MAP_READ = 0x0004
        SHM_SIZE = 32768
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        if not self._shm_handle:
            self._shm_handle = kernel32.OpenFileMappingW(FILE_MAP_READ, False, "Local\\SCSTelemetry")
            if not self._shm_handle:
                return None
            self._shm_ptr = kernel32.MapViewOfFile(self._shm_handle, FILE_MAP_READ, 0, 0, SHM_SIZE)
            if not self._shm_ptr:
                kernel32.CloseHandle(self._shm_handle)
                self._shm_handle = None
                return None

        buf = ctypes.string_at(self._shm_ptr, 2048)
        if buf[0] == 0:
            return None
        paused = buf[4] != 0
        speed_mps = struct.unpack_from("<f", buf, 700)[0]
        odometer_km = struct.unpack_from("<f", buf, 948)[0]
        wipers_on = buf[1500] != 0
        return TelemetrySample(paused=paused, speed_mps=speed_mps, odometer_km=odometer_km, wipers_on=wipers_on)

    def _read_http(self) -> Optional[TelemetrySample]:
        try:
            with urllib.request.urlopen(self.http_url, timeout=0.5) as r:
                d = json.loads(r.read().decode("utf-8"))
            truck = d.get("truck", {})
            game = d.get("game", {})
            if not game.get("connected", False):
                return None
            return TelemetrySample(
                paused=bool(game.get("paused", False)),
                speed_mps=float(truck.get("speed", 0.0)) / 3.6,
                odometer_km=float(truck.get("odometer", 0.0)),
                wipers_on=bool(truck.get("wipersOn", False)),
            )
        except Exception:
            return None

    def read(self) -> Optional[TelemetrySample]:
        if self._tt is not None:
            try:
                d = self._tt.get_data()
                if d and d.get("sdkActive"):
                    return TelemetrySample(
                        paused=bool(d.get("paused", False)),
                        speed_mps=float(d.get("speed", 0.0)),
                        odometer_km=float(d.get("truckOdometer", 0.0)),
                        wipers_on=bool(d.get("wipers", False)),
                    )
            except Exception:
                pass

        s = self._read_win32_shm()
        if s is not None:
            return s
        return self._read_http()


class DirtStateMachine:
    def __init__(
        self,
        mod_dir: Path,
        edition: str = "auto",
        km_light: float = DEFAULT_KM_LIGHT,
        km_medium: float = DEFAULT_KM_MEDIUM,
        km_heavy: float = DEFAULT_KM_HEAVY,
        rain_wiper_sec: float = DEFAULT_RAIN_WIPER_SEC,
        state_file: Path = STATE_JSON,
    ) -> None:
        self.mod_dir = mod_dir
        self.edition = set_dirt_state.resolve_edition(edition, mod_dir)
        self.km_light = km_light
        self.km_medium = km_medium
        self.km_heavy = km_heavy
        self.rain_wiper_sec = rain_wiper_sec
        self.state_file = state_file

        self.dry_km: float = 0.0
        self.wiper_active_sec: float = 0.0
        self.current_state: str = "clean"
        self.last_odometer: Optional[float] = None
        self._load()

    def _load(self) -> None:
        if self.state_file.exists():
            try:
                d = json.loads(self.state_file.read_text(encoding="utf-8"))
                self.dry_km = float(d.get("dry_km", 0.0))
                self.current_state = str(d.get("current_state", "clean"))
            except Exception:
                pass

    def _save_progress(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "edition": self.edition,
            "current_state": self.current_state,
            "dry_km": round(self.dry_km, 2),
            "wiper_active_sec": round(self.wiper_active_sec, 1),
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        self.state_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    def target_dry_state(self) -> str:
        if self.dry_km >= self.km_heavy:
            return "heavy_100"
        if self.dry_km >= self.km_medium:
            return "medium_60"
        if self.dry_km >= self.km_light:
            return "light_30"
        return "clean"

    def step(self, sample: TelemetrySample, dt_sec: float) -> Optional[str]:
        if sample.paused:
            return None

        delta_km = 0.0
        if self.last_odometer is not None:
            diff = sample.odometer_km - self.last_odometer
            if 0.0 < diff < 5.0:
                delta_km = diff
        self.last_odometer = sample.odometer_km

        if sample.wipers_on and abs(sample.speed_mps) > 1.0:
            self.wiper_active_sec += dt_sec
        else:
            self.wiper_active_sec = max(0.0, self.wiper_active_sec - dt_sec * 0.25)

        new_state: Optional[str] = None
        if self.wiper_active_sec >= self.rain_wiper_sec and self.current_state in ("light_30", "medium_60", "heavy_100"):
            self.wiper_active_sec = 0.0
            self.dry_km = 120.0
            new_state = "rain_washed"
        else:
            rate = 0.15 if sample.wipers_on else 1.0
            self.dry_km += delta_km * rate
            desired = self.target_dry_state()
            if self.current_state == "rain_washed":
                if self.dry_km >= self.km_medium:
                    new_state = desired
            elif desired != self.current_state:
                new_state = desired

        if new_state and new_state != self.current_state:
            self.current_state = set_dirt_state.apply_state(
                new_state, self.mod_dir, self.state_file, edition=self.edition
            )
            self._save_progress()
            return self.current_state

        return None


def run_sim_test(mod_dir: Path, edition: str) -> int:
    ed = set_dirt_state.resolve_edition(edition, mod_dir)
    print(f"=== 运行 [{ed}] 5 态自动演进离线仿真自检 ===")
    sim_state_file = ROOT / "build" / "_temp" / f"sim_dirt_state_{ed}.json"
    if sim_state_file.exists():
        sim_state_file.unlink()
    sm = DirtStateMachine(mod_dir=mod_dir, edition=ed, state_file=sim_state_file)
    set_dirt_state.apply_state("clean", mod_dir, sim_state_file, edition=ed)
    sm.current_state = "clean"
    sm.dry_km = 0.0

    odo = 10000.0
    transitions = []
    for _ in range(380):
        odo += 2.5
        tr = sm.step(TelemetrySample(paused=False, speed_mps=25.0, odometer_km=odo, wipers_on=False), dt_sec=1.0)
        if tr:
            transitions.append((round(sm.dry_km, 1), tr))
            print(f"  [SIM {ed}] dry_km={sm.dry_km:6.1f} -> {tr}")

    for _ in range(45):
        odo += 0.02
        tr = sm.step(TelemetrySample(paused=False, speed_mps=20.0, odometer_km=odo, wipers_on=True), dt_sec=1.0)
        if tr:
            transitions.append((round(sm.dry_km, 1), tr))
            print(f"  [SIM {ed} 雨/雪刮水>=40s] -> {tr} (回落 dry_km={sm.dry_km:.1f})")

    for _ in range(150):
        odo += 2.4
        tr = sm.step(TelemetrySample(paused=False, speed_mps=25.0, odometer_km=odo, wipers_on=False), dt_sec=1.0)
        if tr:
            transitions.append((round(sm.dry_km, 1), tr))
            print(f"  [SIM {ed} 继续行驶] dry_km={sm.dry_km:6.1f} -> {tr}")

    expected = ["light_30", "medium_60", "heavy_100", "rain_washed", "medium_60"]
    got = [t[1] for t in transitions]
    ok = got == expected
    print(f"[{'PASS' if ok else 'FAIL'}] [{ed}] 仿真状态序列: {got}")
    set_dirt_state.apply_state("medium_60", mod_dir, edition=ed)
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="2025 Volvo VNL 玻璃污渍全自动遥测守护进程（支持原版/冬季版）")
    parser.add_argument(
        "--mod-dir",
        type=Path,
        default=ROOT / "dist" / "volvo_vnl2025_dirt_mod",
        help="本地文件夹型 Mod 路径",
    )
    parser.add_argument("--edition", choices=["auto", "standard", "winter"], default="auto")
    parser.add_argument("--km-light", type=float, default=DEFAULT_KM_LIGHT)
    parser.add_argument("--km-medium", type=float, default=DEFAULT_KM_MEDIUM)
    parser.add_argument("--km-heavy", type=float, default=DEFAULT_KM_HEAVY)
    parser.add_argument("--rain-sec", type=float, default=DEFAULT_RAIN_WIPER_SEC)
    parser.add_argument("--sim-test", action="store_true")
    args = parser.parse_args()

    if args.sim_test:
        return run_sim_test(args.mod_dir, args.edition)

    sm = DirtStateMachine(
        mod_dir=args.mod_dir,
        edition=args.edition,
        km_light=args.km_light,
        km_medium=args.km_medium,
        km_heavy=args.km_heavy,
        rain_wiper_sec=args.rain_sec,
    )
    reader = TelemetryReader()
    print(f"[START] VNL 2025 Glass Dirt Auto Daemon [{sm.edition.upper()}]")
    print(f"        Mod 目录: {args.mod_dir}")
    print(f"        当前状态: {sm.current_state} (已累计 {sm.dry_km:.1f} km)")
    print("        等待 ATS 游戏与 scs-sdk-plugin 遥测连接... (按 Ctrl+C 退出)")

    last_t = time.monotonic()
    last_save = time.monotonic()
    connected = False
    try:
        while True:
            time.sleep(1.0)
            now = time.monotonic()
            dt = now - last_t
            last_t = now
            sample = reader.read()
            if sample is None:
                if connected:
                    print("[INFO] ATS 遥测断开，已保存进度。")
                    sm._save_progress()
                    connected = False
                continue
            if not connected:
                print(f"[INFO] 已连接 ATS 遥测！当前总里程={sample.odometer_km:.1f} km")
                connected = True

            tr = sm.step(sample, dt)
            if tr:
                print(f"[SWITCH] [{sm.edition}] 玻璃状态自动切换 -> {tr} (dry_km={sm.dry_km:.1f} km)")
            if now - last_save > 30.0:
                sm._save_progress()
                last_save = now
    except KeyboardInterrupt:
        sm._save_progress()
        print("\n[EXIT] 守护进程已退出并保存进度。")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
