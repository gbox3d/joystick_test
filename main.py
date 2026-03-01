from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DEFAULT_DURATION = 10.0
DEFAULT_SAMPLE_RATE = 20.0
DEFAULT_DEADZONE = 0.05
AXIS_NAMES = ["X", "Y", "Z", "Rx", "Ry", "Rz", "Slider0", "Slider1"]

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")


@dataclass(slots=True)
class DeviceInfo:
    index: int
    name: str
    guid: str
    axes: int
    buttons: int
    hats: int


@dataclass(slots=True)
class JoystickState:
    axes: list[float]
    buttons: list[bool]
    hats: list[list[int]]


class JsonlLogger:
    def __init__(self, path: Path | None):
        self.path = path
        self._fp = None
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._fp = path.open("w", encoding="utf-8", newline="\n")

    def write(self, payload: dict[str, Any]) -> None:
        if self._fp is None:
            return
        self._fp.write(json.dumps(payload, ensure_ascii=True) + "\n")
        self._fp.flush()

    def close(self) -> None:
        if self._fp is not None:
            self._fp.close()
            self._fp = None


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CLI tester for standard USB and Xbox-compatible joysticks"
    )
    parser.add_argument("--list", action="store_true", help="List detected joystick devices and exit")
    parser.add_argument("--device-index", type=int, default=0, help="Joystick index to open")
    parser.add_argument(
        "--device-name",
        default="",
        help="Open the first device whose name contains this text (case-insensitive)",
    )
    parser.add_argument(
        "--duration",
        type=float,
        default=DEFAULT_DURATION,
        help="Capture duration in seconds, use 0 for infinite",
    )
    parser.add_argument(
        "--sample-rate",
        type=float,
        default=DEFAULT_SAMPLE_RATE,
        help="Sampling rate in Hz",
    )
    parser.add_argument(
        "--deadzone",
        type=float,
        default=DEFAULT_DEADZONE,
        help="Axis deadzone applied before comparison/logging",
    )
    parser.add_argument(
        "--log-file",
        default="",
        help="Write JSONL session log to this file",
    )
    parser.add_argument(
        "--summary-file",
        default="",
        help="Write final JSON summary to this file",
    )
    parser.add_argument("--json", action="store_true", help="Print each emitted sample as JSON")
    parser.add_argument(
        "--summary-json",
        action="store_true",
        help="Print the final summary as JSON",
    )
    parser.add_argument(
        "--print-unchanged",
        action="store_true",
        help="Print every sample instead of only changed samples",
    )
    parser.add_argument(
        "--fail-if-no-input",
        action="store_true",
        help="Exit with code 4 if no active input was detected during capture",
    )
    return parser


def load_pygame() -> Any:
    try:
        import pygame
    except ImportError as exc:
        raise RuntimeError("pygame is required. Run: uv sync") from exc
    return pygame


def apply_deadzone(value: float, deadzone: float) -> float:
    if abs(value) < deadzone:
        return 0.0
    return value


def axis_label(index: int) -> str:
    if index < len(AXIS_NAMES):
        return AXIS_NAMES[index]
    return f"Axis{index}"


def joystick_guid(joystick: Any) -> str:
    get_guid = getattr(joystick, "get_guid", None)
    if callable(get_guid):
        try:
            return str(get_guid())
        except Exception:
            return ""
    return ""


def discover_devices(pygame: Any) -> list[DeviceInfo]:
    devices: list[DeviceInfo] = []
    for index in range(pygame.joystick.get_count()):
        joystick = pygame.joystick.Joystick(index)
        joystick.init()
        devices.append(
            DeviceInfo(
                index=index,
                name=joystick.get_name(),
                guid=joystick_guid(joystick),
                axes=joystick.get_numaxes(),
                buttons=joystick.get_numbuttons(),
                hats=joystick.get_numhats(),
            )
        )
        joystick.quit()
    return devices


def list_devices(devices: list[DeviceInfo]) -> int:
    if not devices:
        print("No joystick devices found.")
        return 0

    for device in devices:
        print(
            f"[{device.index}] {device.name}  "
            f"axes={device.axes} buttons={device.buttons} hats={device.hats} "
            f"guid={device.guid or '-'}"
        )
    return 0


def select_device(devices: list[DeviceInfo], args: argparse.Namespace) -> DeviceInfo | None:
    if args.device_name:
        needle = args.device_name.lower()
        for device in devices:
            if needle in device.name.lower():
                return device
        return None

    for device in devices:
        if device.index == args.device_index:
            return device
    return None


def open_device(pygame: Any, info: DeviceInfo) -> Any:
    joystick = pygame.joystick.Joystick(info.index)
    joystick.init()
    return joystick


def read_state(joystick: Any, deadzone: float) -> JoystickState:
    axes = [
        round(apply_deadzone(float(joystick.get_axis(i)), deadzone), 4)
        for i in range(joystick.get_numaxes())
    ]
    buttons = [bool(joystick.get_button(i)) for i in range(joystick.get_numbuttons())]
    hats = [list(joystick.get_hat(i)) for i in range(joystick.get_numhats())]
    return JoystickState(axes=axes, buttons=buttons, hats=hats)


def state_to_payload(state: JoystickState) -> dict[str, Any]:
    return {
        "axes": state.axes,
        "axes_named": {axis_label(i): value for i, value in enumerate(state.axes)},
        "buttons": state.buttons,
        "buttons_pressed": [i + 1 for i, pressed in enumerate(state.buttons) if pressed],
        "hats": state.hats,
    }


def state_changed(prev: JoystickState | None, cur: JoystickState) -> bool:
    if prev is None:
        return True
    return prev.axes != cur.axes or prev.buttons != cur.buttons or prev.hats != cur.hats


def has_active_input(state: JoystickState) -> bool:
    if any(abs(v) > 0.0 for v in state.axes):
        return True
    if any(state.buttons):
        return True
    if any(hat != [0, 0] for hat in state.hats):
        return True
    return False


def format_human_state(state: JoystickState) -> str:
    axes = " ".join(f"{axis_label(i)}={value:+0.4f}" for i, value in enumerate(state.axes))
    pressed = [str(i + 1) for i, value in enumerate(state.buttons) if value]
    hats = ", ".join(f"hat{i}={tuple(value)}" for i, value in enumerate(state.hats)) or "-"
    return (
        f"axes[{axes}] "
        f"buttons[{','.join(pressed) if pressed else '-'}] "
        f"hats[{hats}]"
    )


def build_summary(
    args: argparse.Namespace,
    device: DeviceInfo,
    sample_count: int,
    change_count: int,
    active_samples: int,
    first_active_at: float | None,
    button_press_counts: list[int],
    axis_min: list[float],
    axis_max: list[float],
    hat_change_count: int,
    last_state: JoystickState | None,
    started_at: float,
) -> dict[str, Any]:
    duration_actual = max(0.0, time.monotonic() - started_at)
    return {
        "device": {
            "index": device.index,
            "name": device.name,
            "guid": device.guid,
            "axes": device.axes,
            "buttons": device.buttons,
            "hats": device.hats,
        },
        "capture": {
            "duration_requested_s": args.duration,
            "duration_actual_s": round(duration_actual, 3),
            "sample_rate_hz": args.sample_rate,
            "deadzone": args.deadzone,
        },
        "results": {
            "samples": sample_count,
            "state_changes": change_count,
            "active_samples": active_samples,
            "input_detected": active_samples > 0,
            "first_active_at_s": None if first_active_at is None else round(first_active_at, 3),
            "button_press_counts": button_press_counts,
            "hat_change_count": hat_change_count,
            "axis_ranges": [
                {
                    "index": i,
                    "name": axis_label(i),
                    "min": axis_min[i],
                    "max": axis_max[i],
                }
                for i in range(len(axis_min))
            ],
            "last_state": None if last_state is None else state_to_payload(last_state),
        },
    }


def print_summary_human(summary: dict[str, Any]) -> None:
    device = summary["device"]
    capture = summary["capture"]
    results = summary["results"]

    print("\nSummary")
    print(f"  device: {device['name']} (index={device['index']})")
    print(f"  duration: {capture['duration_actual_s']}s / requested={capture['duration_requested_s']}s")
    print(f"  samples: {results['samples']}  changes: {results['state_changes']}  active: {results['active_samples']}")
    print(f"  input_detected: {results['input_detected']}")
    print(f"  button_press_counts: {results['button_press_counts']}")
    print(f"  hat_change_count: {results['hat_change_count']}")
    axis_ranges = ", ".join(
        f"{item['name']}=[{item['min']:+0.4f},{item['max']:+0.4f}]"
        for item in results["axis_ranges"]
    )
    print(f"  axis_ranges: {axis_ranges}")


def write_summary_file(path: Path | None, summary: dict[str, Any]) -> None:
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")


def run_capture(args: argparse.Namespace) -> int:
    pygame = None
    pygame = load_pygame()
    pygame.init()
    pygame.joystick.init()

    logger = JsonlLogger(Path(args.log_file) if args.log_file else None)
    summary_path = Path(args.summary_file) if args.summary_file else None
    joystick = None

    try:
        devices = discover_devices(pygame)
        if args.list:
            return list_devices(devices)

        if not devices:
            print("No joystick devices found.", file=sys.stderr)
            return 2

        device = select_device(devices, args)
        if device is None:
            print("Requested joystick device was not found.", file=sys.stderr)
            return 2

        joystick = open_device(pygame, device)
        print(
            f"Opened device [{device.index}] {device.name} "
            f"(axes={device.axes}, buttons={device.buttons}, hats={device.hats})"
        )
        if args.duration > 0:
            print(f"Capturing for {args.duration:.1f}s at {args.sample_rate:.1f}Hz")
        else:
            print(f"Capturing until Ctrl+C at {args.sample_rate:.1f}Hz")

        logger.write(
            {
                "type": "session_start",
                "timestamp_utc": utc_now_iso(),
                "device": {
                    "index": device.index,
                    "name": device.name,
                    "guid": device.guid,
                    "axes": device.axes,
                    "buttons": device.buttons,
                    "hats": device.hats,
                },
                "args": vars(args),
            }
        )

        period = 1.0 / max(args.sample_rate, 1.0)
        started_at = time.monotonic()
        sample_count = 0
        change_count = 0
        active_samples = 0
        first_active_at: float | None = None
        button_press_counts = [0 for _ in range(device.buttons)]
        axis_min = [1.0 for _ in range(device.axes)]
        axis_max = [-1.0 for _ in range(device.axes)]
        hat_change_count = 0
        prev_state: JoystickState | None = None
        last_state: JoystickState | None = None

        while True:
            now = time.monotonic()
            elapsed = now - started_at
            if args.duration > 0 and elapsed >= args.duration:
                break

            pygame.event.pump()
            state = read_state(joystick, args.deadzone)
            sample_count += 1
            last_state = state

            for i, value in enumerate(state.axes):
                axis_min[i] = min(axis_min[i], value)
                axis_max[i] = max(axis_max[i], value)

            changed = state_changed(prev_state, state)
            if changed:
                change_count += 1
                if prev_state is None:
                    for i, value in enumerate(state.buttons):
                        if value:
                            button_press_counts[i] += 1
                    if any(hat != [0, 0] for hat in state.hats):
                        hat_change_count += 1
                else:
                    for i, value in enumerate(state.buttons):
                        if value and not prev_state.buttons[i]:
                            button_press_counts[i] += 1
                    if state.hats != prev_state.hats:
                        hat_change_count += 1

            active = has_active_input(state)
            if active:
                active_samples += 1
                if first_active_at is None:
                    first_active_at = elapsed

            payload = {
                "type": "sample",
                "seq": sample_count,
                "t_rel_s": round(elapsed, 3),
                "changed": changed,
                "active": active,
                **state_to_payload(state),
            }

            if args.print_unchanged or changed:
                if args.json:
                    print(json.dumps(payload, ensure_ascii=True))
                else:
                    print(f"t={elapsed:7.3f}s  {format_human_state(state)}")

            logger.write(payload)

            prev_state = state
            sleep_time = period - (time.monotonic() - now)
            if sleep_time > 0:
                time.sleep(sleep_time)

        summary = build_summary(
            args=args,
            device=device,
            sample_count=sample_count,
            change_count=change_count,
            active_samples=active_samples,
            first_active_at=first_active_at,
            button_press_counts=button_press_counts,
            axis_min=axis_min,
            axis_max=axis_max,
            hat_change_count=hat_change_count,
            last_state=last_state,
            started_at=started_at,
        )

        logger.write(
            {
                "type": "summary",
                "timestamp_utc": utc_now_iso(),
                **summary,
            }
        )
        write_summary_file(summary_path, summary)

        if args.summary_json:
            print(json.dumps(summary, ensure_ascii=True, indent=2))
        else:
            print_summary_human(summary)

        if args.fail_if_no_input and not summary["results"]["input_detected"]:
            return 4
        return 0

    except KeyboardInterrupt:
        print("\nInterrupted by user.")
        return 130
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 3
    finally:
        if joystick is not None:
            try:
                joystick.quit()
            except Exception:
                pass
        logger.close()
        if pygame is not None:
            try:
                pygame.joystick.quit()
                pygame.quit()
            except Exception:
                pass


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return run_capture(args)


if __name__ == "__main__":
    raise SystemExit(main())
