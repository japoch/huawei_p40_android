"""Check the bootloader state and return the selected phone to Android."""

import re
import subprocess
from dataclasses import dataclass
from time import monotonic, sleep
from typing import TypedDict

from .commands import DeviceReportError, run_tool


@dataclass(frozen=True)
class FastbootOptions:
  """Executable, optional serial override, and wait limit for a Fastboot check."""

  path: str
  serial: str | None
  timeout: int


class FastbootReport(TypedDict):
  """Lock state and recovery status observed during a Fastboot check."""

  serial: str
  bootloader_state: str
  source: str | None
  android_reachable: bool | None
  diagnostics: list[str]


def _fastboot_devices(command: list[str], timeout: float) -> set[str]:
  stdout, _ = run_tool(command, ["devices"], timeout, tool="Fastboot")
  return {
    fields[0] for line in stdout.splitlines()
    if len(fields := line.split()) >= 2 and fields[1] == "fastboot"
  }


def _wait_for_fastboot(command: list[str], serial: str, timeout: int) -> None:
  deadline = monotonic() + timeout
  while (remaining := deadline - monotonic()) > 0:
    if serial in _fastboot_devices(command, remaining):
      return
    sleep(min(0.5, max(0.0, deadline - monotonic())))
  raise DeviceReportError(f"Fastboot-Gerät {serial} wurde innerhalb von {timeout} Sekunden nicht gefunden.")


def _read_fastboot_status(
  command: list[str], timeout: int, manufacturer: str, report: FastbootReport,
) -> None:
  queries = [(["getvar", "unlocked"], r"unlocked\s*:\s*(yes|no|true|false|1|0)")]
  if manufacturer.casefold() == "huawei":
    queries.append((["oem", "get-bootinfo"], r"bootloader lock state\s*:\s*(locked|unlocked|relocked)"))
  states = {"yes": "unlocked", "true": "unlocked", "1": "unlocked", "no": "locked", "false": "locked", "0": "locked"}
  for query, pattern in queries:
    source = " ".join(query)
    try:
      stdout, stderr = run_tool(command, query, timeout, tool="Fastboot")
    except (DeviceReportError, OSError) as error:
      report["diagnostics"].append(f"{source}: {error}")
      continue
    # Fastboot can report values on stderr, including OEM replies prefixed with "(bootloader)".
    match = re.search(rf"^\s*(?:\(bootloader\)\s*)?{pattern}\s*$", f"{stdout}\n{stderr}", re.I | re.M)
    if match:
      value = match[1].casefold()
      report["bootloader_state"] = states.get(value, value)
      report["source"] = source
      return
    report["diagnostics"].append(f"{source}: Keine auswertbare Antwort zum Bootloader-Status.")


def collect_fastboot(
  adb_command: list[str], adb_serial: str, manufacturer: str, options: FastbootOptions, *, adb_timeout: int,
) -> FastbootReport:
  """Read the selected phone's bootloader state and confirm its return to ADB."""
  serial = options.serial or adb_serial
  report: FastbootReport = {
    "serial": serial,
    "bootloader_state": "unknown",
    "source": None,
    "android_reachable": None,
    "diagnostics": [],
  }
  if ":" in adb_serial or "._adb-tls-" in adb_serial or adb_serial.startswith("emulator-"):
    report["diagnostics"].append("Die Fastboot-Prüfung benötigt ein lokal per USB angeschlossenes Telefon.")
    return report

  adb = [*adb_command, "-s", adb_serial]
  fastboot = [options.path]
  timeout = options.timeout
  try:
    if serial in _fastboot_devices(fastboot, adb_timeout):
      raise DeviceReportError(f"Fastboot-Gerät {serial} ist bereits verbunden. Seriennummer prüfen.")
    try:
      run_tool(adb, ["reboot", "bootloader"], adb_timeout)
    except DeviceReportError as error:
      if not isinstance(error.__cause__, subprocess.TimeoutExpired):
        raise
      # A timed-out ADB command may still have triggered the reboot. Check the target before giving up.
      report["diagnostics"].append(str(error))
    _wait_for_fastboot(fastboot, serial, timeout)
  except (DeviceReportError, OSError) as error:
    report["diagnostics"].append(str(error))
    return report

  # Only send Fastboot commands after identifying the selected device, even if the status query fails.
  fastboot.extend(("-s", serial))
  try:
    _read_fastboot_status(fastboot, timeout, manufacturer, report)
  finally:
    try:
      run_tool(fastboot, ["reboot"], timeout, tool="Fastboot")
      run_tool(adb, ["wait-for-device"], timeout)
    except (DeviceReportError, OSError) as error:
      report["android_reachable"] = False
      report["diagnostics"].append(f"Rückkehr zu ADB nicht bestätigt: {error}")
    else:
      report["android_reachable"] = True
  return report
