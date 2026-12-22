"""Resolve CLI arguments and INI defaults for the device report."""

import argparse
import sys
from configparser import ConfigParser, Error as ConfigError
from pathlib import Path


DEFAULT_CONFIG = Path(__file__).resolve().parents[2] / "device_report.ini"
REPORT_CONFIG_KEYS = {
  "adb", "host", "port", "serial", "timeout", "output",
  "fastboot_path", "fastboot_serial", "fastboot_timeout",
}
FIRMWARE_CONFIG_KEYS = {"firmware_catalog", "firmware_output", "firmware_timeout"}


def _read_cli_config(path: Path) -> dict[str, str]:
  # Literal values also support Windows paths containing percent signs.
  config = ConfigParser(interpolation=None)
  with path.open(encoding="utf-8-sig") as file:
    config.read_file(file)
  if "device_report" not in config:
    raise ValueError(f"{path}: Abschnitt [device_report] fehlt.")
  values = dict(config["device_report"])
  if unknown := values.keys() - REPORT_CONFIG_KEYS - FIRMWARE_CONFIG_KEYS:
    raise ValueError(f"{path}: Unbekannte Einstellung: {', '.join(sorted(unknown))}.")
  return values


def _add_report_arguments(parser: argparse.ArgumentParser) -> None:
  parser.add_argument("--adb", help="Pfad zu ADB oder Programmname im PATH")
  server = parser.add_mutually_exclusive_group()
  server.add_argument("--host", help="Adresse des ADB-Servers für den Zugriff über das LAN")
  server.add_argument("--local", dest="host", action="store_const", const="", help="Lokalen ADB-Server verwenden")
  parser.add_argument("--port", type=int, help="TCP-Port des ADB-Servers")
  parser.add_argument("--serial", help="Seriennummer aus adb devices -l")
  parser.add_argument("--timeout", type=int, help="Zeitlimit je ADB-Aufruf in Sekunden")
  parser.add_argument("--output", type=Path, help="Pfad zum JSON-Bericht")
  parser.add_argument("--fastboot", action="store_true", default=False, help="Bootloader-Status mit zwei Neustarts abfragen")
  parser.add_argument("--fastboot-path", help="Pfad zu Fastboot oder Programmname im PATH")
  parser.add_argument("--fastboot-serial", help="Fastboot-Seriennummer, falls sie von der ADB-Seriennummer abweicht")
  parser.add_argument("--fastboot-timeout", type=int, help="Zeitlimit für Moduswechsel und Fastboot-Befehle in Sekunden")


def _load_defaults(parser: argparse.ArgumentParser, config_path: Path | None) -> dict[str, str]:
  try:
    defaults = _read_cli_config(DEFAULT_CONFIG)
    if config_path is not None:
      defaults.update(_read_cli_config(config_path))
  except (OSError, ConfigError, ValueError) as error:
    parser.error(f"Fehler beim Lesen der CLI-Konfiguration: {error}")
  return defaults


def _report_options(parser: argparse.ArgumentParser, values: dict) -> argparse.Namespace:
  if missing := REPORT_CONFIG_KEYS - values.keys():
    parser.error(f"Fehlende CLI-Einstellungen: {', '.join(sorted(missing))}.")
  if not all(values[key] for key in ("adb", "output", "fastboot_path")):
    parser.error("Die Einstellungen adb, output und fastboot_path benötigen einen Wert.")

  args = argparse.Namespace(**values)
  try:
    args.port, args.timeout, args.fastboot_timeout = int(args.port), int(args.timeout), int(args.fastboot_timeout)
  except ValueError:
    parser.error("Port und Zeitlimit müssen ganze Zahlen sein.")
  if not 1 <= args.port <= 65535:
    parser.error("--port muss zwischen 1 und 65535 liegen.")
  if min(args.timeout, args.fastboot_timeout) < 1:
    parser.error("--timeout und --fastboot-timeout müssen mindestens eine Sekunde betragen.")
  args.host = args.host or None
  if args.fastboot and args.host not in (None, "localhost", "127.0.0.1", "::1"):
    parser.error("--fastboot benötigt den USB-Rechner mit lokalem ADB-Server. Bei konfiguriertem LAN-Host --local angeben.")
  args.serial = args.serial or None
  args.output = Path(args.output)
  return args


def _firmware_options(parser: argparse.ArgumentParser, values: dict, input_path: Path) -> argparse.Namespace:
  if not (catalog := values.get("firmware_catalog")) or not (output := values.get("firmware_output")):
    parser.error("Firmware-Katalog und Zielordner über die Konfiguration oder --catalog und --output angeben.")
  try:
    timeout = int(values.get("firmware_timeout", ""))
  except ValueError:
    parser.error("Das Firmware-Zeitlimit muss eine ganze Zahl sein.")
  if timeout < 1:
    parser.error("Das Firmware-Zeitlimit muss mindestens eine Sekunde betragen.")
  return argparse.Namespace(
    command="download-firmware", input=input_path, catalog=Path(catalog), output=Path(output), timeout=timeout,
  )


def parse_cli_args(argv: list[str] | None) -> argparse.Namespace:
  """Parse a subcommand and resolve its explicit options and configuration defaults."""
  arguments = list(sys.argv[1:] if argv is None else argv)
  # Earlier versions accepted report flags without a subcommand.
  if not arguments or (arguments[0].startswith("-") and arguments[0] not in ("-h", "--help")):
    arguments.insert(0, "report")

  parser = argparse.ArgumentParser(description="Android-Geräteberichte erstellen und auswerten.")
  commands = parser.add_subparsers(dest="command", required=True)
  report = commands.add_parser("report", help="Gerätebericht über ADB erstellen", argument_default=argparse.SUPPRESS)
  offline = commands.add_parser("analyze", help="Gespeicherten Gerätebericht auswerten", argument_default=argparse.SUPPRESS)
  firmware = commands.add_parser(
    "download-firmware", help="Passende Hersteller-Firmware herunterladen", argument_default=argparse.SUPPRESS,
  )
  _add_report_arguments(report)
  firmware.add_argument("--catalog", dest="firmware_catalog", type=Path, help="JSON-Katalog mit Firmware-Paketen")
  firmware.add_argument("--output", dest="firmware_output", type=Path, help="Zielordner für Firmware-Pakete")
  firmware.add_argument("--timeout", dest="firmware_timeout", type=int, help="Netzwerk-Zeitlimit in Sekunden")
  for command in (offline, firmware):
    command.add_argument("--input", type=Path, help="JSON-Bericht (Standard: Ausgabepfad aus der Konfiguration)")
  for command in (report, offline, firmware):
    command.add_argument("--config", type=Path, help="INI-Datei mit abweichenden Werten zu device_report.ini")

  options = vars(parser.parse_args(arguments))
  config_path = options.pop("config", None)
  if options["command"] == "report":
    return _report_options(report, _load_defaults(report, config_path) | options)

  command = commands.choices[options["command"]]
  defaults = _load_defaults(command, config_path) if command is firmware or "input" not in options else {}
  if not (input_path := options.get("input") or defaults.get("output")):
    command.error("Die Einstellung output oder --input benötigt einen Pfad zum Gerätebericht.")
  if command is firmware:
    return _firmware_options(firmware, defaults | options, Path(input_path))
  return argparse.Namespace(command="analyze", input=Path(input_path))
