"""Coordinate report collection and present the result in the terminal."""

import json
from argparse import Namespace
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile

from rich.console import Console

from .adb import adb_command, collect_report
from .analysis import analyze_report
from .commands import DeviceReportError
from .config import parse_cli_args
from .fastboot import FastbootOptions, collect_fastboot
from .firmware import download_firmware
from .presentation import show_analysis, show_summary
from .vintf import VINTF_SUMMARY_NAME, export_vintf
from .vintf_analysis import build_vintf_report


def _write_text(path: Path, contents: str) -> None:
  path.parent.mkdir(parents=True, exist_ok=True)
  # Stage the file on the same filesystem for an atomic replacement.
  file = NamedTemporaryFile(
    mode="w", encoding="utf-8", newline="\n", dir=path.parent, delete=False,
  )
  temporary_path = Path(file.name)
  try:
    with file:
      file.write(contents)
    temporary_path.replace(path)
  finally:
    temporary_path.unlink(missing_ok=True)


def _write_report(path: Path, report: dict) -> None:
  _write_text(path, json.dumps(report, ensure_ascii=False, indent=2) + "\n")


def _read_report(path: Path) -> dict:
  report = json.loads(path.read_text(encoding="utf-8-sig"))
  if not isinstance(report, dict):
    raise ValueError("Der Gerätebericht muss ein JSON-Objekt sein.")
  return report


def _create_report(args) -> int:
  console = Console()
  fastboot = None
  vintf_path = None
  vintf_error = None
  try:
    report = collect_report(
      adb=args.adb, host=args.host, port=args.port, serial=args.serial, timeout=args.timeout,
    )
    adb = adb_command(args.adb, args.host, args.port)
    try:
      vintf_path = export_vintf(
        [*adb, "-s", report["serial"]], report["details"].get("vintf_sources", []), args.output, args.timeout,
      )
    except (DeviceReportError, OSError) as error:
      vintf_error = f"VINTF-Export fehlgeschlagen: {error}"
      report["diagnostics"].append(vintf_error)
    if vintf_path is not None:
      report["vintf_export"] = vintf_path.relative_to(args.output.parent).as_posix()
    _write_report(args.output, report)
    if args.fastboot:
      console.out("Fastboot-Prüfung läuft. Das Telefon startet vorübergehend in den Bootloader.")
      fastboot = collect_fastboot(
        adb,
        report["serial"],
        report["properties"].get("ro.product.manufacturer", ""),
        FastbootOptions(args.fastboot_path, args.fastboot_serial, args.fastboot_timeout),
        adb_timeout=args.timeout,
      )
      report["fastboot"] = fastboot
      report["analysis"] = analyze_report(report)
      _write_report(args.output, report)
  except (DeviceReportError, OSError) as error:
    Console(stderr=True).out(f"Fehler: {error}", style="bold red", highlight=False)
    return 1

  show_summary(console, report)
  console.out(f"Bericht: {args.output}", highlight=False)
  if vintf_path is not None:
    console.out(f"VINTF: {vintf_path}", highlight=False)
    console.out(f"VINTF-TXT: {vintf_path / VINTF_SUMMARY_NAME}", highlight=False)
  if vintf_error is not None:
    Console(stderr=True).out(vintf_error, style="bold red", highlight=False)
  if fastboot is not None and (fastboot["bootloader_state"] == "unknown" or fastboot["android_reachable"] is not True):
    for diagnostic in fastboot["diagnostics"]:
      Console(stderr=True).out(f"Fastboot: {diagnostic}", style="bold red", highlight=False)
    return 1
  return int(vintf_error is not None)


def _analyze_report_file(path: Path) -> int:
  try:
    report = _read_report(path)
    report["analysis"] = analyze_report(report)
    vintf = build_vintf_report(path, report)
    vintf_path = path.with_suffix(".vintf.md")
    if vintf is not None:
      _write_text(vintf_path, vintf.markdown)
  except (OSError, ValueError) as error:
    Console(stderr=True).out(f"Fehler beim Analysieren von {path}: {error}", style="bold red", highlight=False)
    return 1

  console = Console()
  show_analysis(console, report)
  if vintf is not None:
    console.out(
      f"VINTF-Bericht: {vintf_path} (Manifeste {vintf.manifests}, Matrizen {vintf.matrices}, "
      f"Hardwarebereiche {vintf.hardware_areas})",
      highlight=False,
    )
  console.out(f"Analysierter Bericht: {path}", highlight=False)
  return 0


def _download_firmware(args: Namespace) -> int:
  console = Console()
  try:
    report = _read_report(args.input)
    with console.status("Firmware wird ausgewählt und heruntergeladen …"):
      path = download_firmware(report, args.catalog, args.output, timeout=args.timeout)
  except (OSError, HTTPException, ValueError) as error:
    Console(stderr=True).out(f"Firmware-Download fehlgeschlagen: {error}", style="bold red", highlight=False)
    return 1
  console.out(f"Firmware: {path}", highlight=False)
  return 0


def main(argv: list[str] | None = None) -> int:
  """Run the selected CLI subcommand and return its process exit code."""
  args = parse_cli_args(argv)
  if args.command == "analyze":
    return _analyze_report_file(args.input)
  if args.command == "download-firmware":
    return _download_firmware(args)
  return _create_report(args)
