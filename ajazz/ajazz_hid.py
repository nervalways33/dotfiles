"""HIDraw driver for AJAZZ NearLink (AJ179 NL / 7768:642d) mice."""

from dataclasses import dataclass
import glob
import os
import select
import subprocess
from typing import Optional


VENDOR_ID = 0x7768
WIRED_PIDS = {0x6D2D, 0x6D26}
DONGLE_PIDS = {0x642D, 0x6426}
PRODUCT_IDS = WIRED_PIDS | DONGLE_PIDS
BT_VENDOR_ID = 0xCD26
BT_PRODUCT_ID = 0x10A5

# Button function codes observed in report 0x06 cmd 0x10
BUTTON_TYPES = {
    0x10: "Mouse",
    0x1F: "DPI / Special",
    0x20: "Keyboard",
    0x30: "Media",
    0x40: "Macro",
    0x00: "Disabled",
}

MOUSE_BUTTON_CODES = {
    0x01: "Left Click",
    0x02: "Right Click",
    0x04: "Middle Click",
    0x08: "Back (Side 1)",
    0x10: "Forward (Side 2)",
    0x20: "Extra 1",
    0x40: "Extra 2",
}

SPECIAL_CODES = {
    0x00: "None / Disabled",
    0x01: "DPI Loop",
    0x02: "DPI +",
    0x03: "DPI -",
}

BUTTON_NAMES = [
    "Left Button",
    "Right Button",
    "Middle Button",
    "Forward (Side)",
    "Back (Side)",
    "Slot 6",
    "Slot 7",
    "DPI Button",
    "Slot 9",
]


@dataclass
class ButtonBinding:
    index: int
    name: str
    raw: bytes

    @property
    def description(self) -> str:
        btype, bcode, bmod, bextra = self.raw[0], self.raw[1], self.raw[2], self.raw[3]
        if btype == 0x10:
            return MOUSE_BUTTON_CODES.get(bcode, f"Mouse 0x{bcode:02x}")
        if btype == 0x1F:
            return SPECIAL_CODES.get(bcode, f"Special 0x{bcode:02x}")
        if btype == 0x00 and bcode == 0x00:
            return "Disabled"
        return f"Type 0x{btype:02x} Code 0x{bcode:02x} ({bmod:02x} {bextra:02x})"


@dataclass
class MouseState:
    mode: str  # "nearlink" or "bluetooth"
    hidraw_path: str
    device_name: str
    battery_pct: Optional[int]
    charging: Optional[bool]
    dongle_pid: Optional[int]
    mouse_pid: Optional[int]
    fw_version: str
    online: bool
    polling_rate_hz: Optional[int]
    dpi_count: int
    active_dpi_index: int
    dpi_stages: list[int]
    sleep_seconds: Optional[int]
    buttons: list[ButtonBinding]
    raw_05: bytes
    raw_10: bytes
    raw_bat: bytes


def find_ajazz_device() -> tuple[str, str, str]:
    """Find AJAZZ NearLink vendor HID (0xFFB2) or Bluetooth AJ179 NL hidraw.

    Prefers wired USB (0x6D2D) over wireless dongle (0x642D), and NearLink over Bluetooth.
    Returns (mode, hidraw_path, device_name).
    """
    dongle_match: Optional[tuple[str, str, str]] = None
    bt_match: Optional[tuple[str, str, str]] = None

    for sys_path in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        uevent_path = os.path.join(sys_path, "device", "uevent")
        desc_path = os.path.join(sys_path, "device", "report_descriptor")
        try:
            with open(uevent_path, "r", encoding="utf-8", errors="ignore") as f:
                uevent = f.read()
        except OSError:
            continue

        hid_id = ""
        hid_name = "AJAZZ AJ179 NL"
        for line in uevent.splitlines():
            if line.startswith("HID_ID="):
                hid_id = line.split("=", 1)[1].strip()
            elif line.startswith("HID_NAME="):
                hid_name = line.split("=", 1)[1].strip()

        parts = hid_id.split(":")
        if len(parts) != 3:
            continue
        try:
            bus = int(parts[0], 16)
            vid = int(parts[1], 16)
            pid = int(parts[2], 16)
        except ValueError:
            continue

        dev_name = os.path.basename(sys_path)
        if vid == VENDOR_ID and pid in PRODUCT_IDS:
            try:
                with open(desc_path, "rb") as f:
                    desc = f.read()
            except OSError:
                continue
            if b"\x06\xb2\xff" in desc:
                if pid in WIRED_PIDS:
                    return "nearlink", f"/dev/{dev_name}", hid_name
                dongle_match = ("nearlink", f"/dev/{dev_name}", hid_name)

        if bus == 0x05 and ((vid == BT_VENDOR_ID and pid == BT_PRODUCT_ID) or "AJ179" in hid_name.upper()):
            bt_match = ("bluetooth", f"/dev/{dev_name}", hid_name)

    if dongle_match is not None:
        return dongle_match
    if bt_match is not None:
        return bt_match

    raise FileNotFoundError(
        "AJAZZ AJ179 NL not found (neither NearLink dongle/USB nor Bluetooth)."
    )


def read_upower_battery(model_hint: str = "AJ179") -> Optional[int]:
    """Query UPower for Bluetooth mouse battery percentage."""
    try:
        out = subprocess.check_output(["upower", "-e"], text=True, stderr=subprocess.DEVNULL, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return None
    for dev in out.splitlines():
        dev = dev.strip()
        if not dev:
            continue
        if "mouse" in dev.lower() or "hid" in dev.lower() or model_hint.lower() in dev.lower():
            try:
                info = subprocess.check_output(["upower", "-i", dev], text=True, stderr=subprocess.DEVNULL, timeout=2)
            except (OSError, subprocess.SubprocessError):
                continue
            if model_hint.lower() in info.lower() or "ajazz" in info.lower() or "mouse" in dev.lower():
                for line in info.splitlines():
                    if "percentage:" in line:
                        val = line.split(":", 1)[1].strip().rstrip("%")
                        try:
                            return int(float(val))
                        except ValueError:
                            pass
    return None


class AjazzNearLinkDevice:
    """Low-level HIDraw communication with AJAZZ NearLink mouse/dongle."""

    def __init__(self, path: Optional[str] = None):
        if path is None:
            self.mode, self.path, self.name = find_ajazz_device()
        else:
            self.mode, self.path, self.name = "nearlink", path, "AJAZZ NearLink"
        self.fd: Optional[int] = None

    def open(self) -> None:
        if self.mode == "nearlink" and self.fd is None:
            self.fd = os.open(self.path, os.O_RDWR | os.O_NONBLOCK)

    def close(self) -> None:
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self) -> "AjazzNearLinkDevice":
        self.open()
        return self

    def __exit__(self, *args) -> None:
        self.close()

    def _drain(self) -> None:
        assert self.fd is not None
        while select.select([self.fd], [], [], 0.005)[0]:
            try:
                os.read(self.fd, 64)
            except BlockingIOError:
                break

    def xfer(
        self,
        packet: bytes,
        expected_rid: Optional[int] = None,
        expected_cmd: Optional[int] = None,
        timeout: float = 0.25,
    ) -> Optional[bytes]:
        assert self.fd is not None
        self._drain()
        os.write(self.fd, packet)
        deadline = os.times().elapsed + timeout
        while True:
            rem = deadline - os.times().elapsed
            if rem <= 0:
                return None
            r, _, _ = select.select([self.fd], [], [], rem)
            if not r:
                return None
            resp = os.read(self.fd, 64)
            if expected_rid is not None and resp[0] != expected_rid:
                continue
            if expected_cmd is not None and len(resp) > 1 and resp[1] != expected_cmd:
                continue
            return resp

    def poll_pending_event(self, timeout: float = 0.15) -> bool:
        """Return True if an unsolicited HID event arrived on the device."""
        if self.fd is None:
            return False
        r, _, _ = select.select([self.fd], [], [], timeout)
        if not r:
            return False
        while select.select([self.fd], [], [], 0.005)[0]:
            try:
                os.read(self.fd, 64)
            except BlockingIOError:
                break
        return True

    def query_rid06(self, cmd: int) -> Optional[bytes]:
        pkt = bytes([0x06, cmd]) + b"\x00" * 62
        return self.xfer(pkt, expected_rid=0x06, expected_cmd=cmd)

    def query_rid07(self, cmd: int) -> Optional[bytes]:
        pkt = bytes([0x07, cmd]) + b"\x00" * 8
        expected_cmd = 0xFA if cmd in (0x06, 0x0D) else (cmd | 0x80)
        expected_rid = 0x06 if cmd in (0x06, 0x0D) else 0x07
        return self.xfer(pkt, expected_rid=expected_rid, expected_cmd=expected_cmd)

    def read_fast_status(self) -> tuple[bool, Optional[int], bool, Optional[int], Optional[int]]:
        """Fast single-packet status read: (online, battery_pct, charging, dpi, polling_hz)."""
        if self.mode == "bluetooth":
            return True, read_upower_battery(), False, None, 125

        raw_05 = self.query_rid06(0x05) or b""
        online = False
        battery_pct: Optional[int] = None
        charging = False
        dpi: Optional[int] = None
        polling_hz: Optional[int] = None

        if len(raw_05) >= 30 and raw_05[0] == 0x06 and raw_05[1] == 0x05:
            online = raw_05[11] != 0
            poll_map = {0x01: 1000, 0x02: 500, 0x04: 250, 0x08: 125, 0x10: 2000, 0x20: 4000, 0x40: 8000}
            polling_hz = poll_map.get(raw_05[12])
            battery_pct = raw_05[13]
            charging = raw_05[14] != 0
            dpi_count = min(raw_05[16], 6)
            active_idx = raw_05[17]
            if 1 <= active_idx <= dpi_count:
                val = int.from_bytes(raw_05[18 + (active_idx - 1) * 2 : 20 + (active_idx - 1) * 2], "little")
                dpi = (val + 1) * 100

        if battery_pct is None:
            raw_bat = self.query_rid07(0x06) or b""
            if len(raw_bat) >= 8 and raw_bat[0] == 0x06 and raw_bat[1] == 0xFA:
                battery_pct = raw_bat[6]
                charging = raw_bat[7] != 0

        return online, battery_pct, charging, dpi, polling_hz

    def read_state(self) -> MouseState:
        if self.mode == "bluetooth":
            return MouseState(
                mode="bluetooth",
                hidraw_path=self.path,
                device_name=self.name,
                battery_pct=read_upower_battery(),
                charging=None,
                dongle_pid=None,
                mouse_pid=BT_PRODUCT_ID,
                fw_version="Bluetooth HID",
                online=True,
                polling_rate_hz=125,
                dpi_count=0,
                active_dpi_index=0,
                dpi_stages=[],
                sleep_seconds=None,
                buttons=[],
                raw_05=b"",
                raw_10=b"",
                raw_bat=b"",
            )

        raw_05 = self.query_rid06(0x05) or b""
        raw_07 = self.query_rid06(0x07) or b""
        raw_10 = self.query_rid06(0x10) or b""
        raw_bat = self.query_rid07(0x06) or b""
        raw_ver = self.query_rid07(0x03) or b""

        battery_pct: Optional[int] = None
        charging: Optional[bool] = None
        if len(raw_bat) >= 8 and raw_bat[0] == 0x06 and raw_bat[1] == 0xFA:
            battery_pct = raw_bat[6]
            charging = raw_bat[7] != 0

        dongle_pid: Optional[int] = None
        if len(raw_07) >= 9 and raw_07[0] == 0x06 and raw_07[1] == 0x07:
            dongle_pid = int.from_bytes(raw_07[7:9], "little")

        mouse_pid: Optional[int] = None
        fw_version = "unknown"
        online = False
        polling_rate_hz: Optional[int] = None
        dpi_count = 0
        active_dpi_index = 0
        dpi_stages: list[int] = []
        sleep_seconds: Optional[int] = None

        if len(raw_05) >= 41 and raw_05[0] == 0x06 and raw_05[1] == 0x05:
            mouse_pid = int.from_bytes(raw_05[7:9], "little")
            fw_version = f"{raw_05[10]}.{raw_05[9]}"
            online = raw_05[11] != 0
            # Polling rate byte at index 12 (observed 0x01 -> 1000Hz)
            poll_map = {0x01: 1000, 0x02: 500, 0x04: 250, 0x08: 125, 0x10: 2000, 0x20: 4000, 0x40: 8000}
            polling_rate_hz = poll_map.get(raw_05[12])
            if battery_pct is None:
                battery_pct = raw_05[13]
            if charging is None:
                charging = raw_05[14] != 0
            dpi_count = min(raw_05[16], 6)
            active_dpi_index = raw_05[17]
            for i in range(dpi_count):
                val = int.from_bytes(raw_05[18 + i * 2 : 20 + i * 2], "little")
                dpi_stages.append((val + 1) * 100)
            sleep_seconds = int.from_bytes(raw_05[39:41], "little")

        if len(raw_ver) >= 8 and raw_ver[0] == 0x07 and raw_ver[1] == 0x83:
            fw_version = f"v{raw_ver[6]}.{raw_ver[7]} (dongle {raw_ver[3]}.{raw_ver[4]}.{raw_ver[5]})"

        buttons: list[ButtonBinding] = []
        if len(raw_10) >= 41 and raw_10[0] == 0x06 and raw_10[1] == 0x10:
            for idx in range(9):
                chunk = raw_10[5 + idx * 4 : 9 + idx * 4]
                name = BUTTON_NAMES[idx] if idx < len(BUTTON_NAMES) else f"Button {idx + 1}"
                buttons.append(ButtonBinding(index=idx, name=name, raw=chunk))

        return MouseState(
            mode="nearlink",
            hidraw_path=self.path,
            device_name=self.name,
            battery_pct=battery_pct,
            charging=charging,
            dongle_pid=dongle_pid,
            mouse_pid=mouse_pid,
            fw_version=fw_version,
            online=online,
            polling_rate_hz=polling_rate_hz,
            dpi_count=dpi_count,
            active_dpi_index=active_dpi_index,
            dpi_stages=dpi_stages,
            sleep_seconds=sleep_seconds,
            buttons=buttons,
            raw_05=raw_05,
            raw_10=raw_10,
            raw_bat=raw_bat,
        )
