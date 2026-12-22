"""Render short capture results and detailed offline analysis in the terminal."""

from rich.console import Console
from rich.table import Table
from rich.text import Text

from .analysis import BOOTLOADER_UNLOCKED


LOCK_LABELS = {
  "locked": "gesperrt",
  "unlocked": "entsperrt",
  "relocked": "erneut gesperrt",
  "conflicting": "widersprüchliche Angaben",
  "unknown": "unbekannt",
}
GSI_LABELS = {
  "baseline_met": "Basismerkmale erfüllt",
  "treble_not_supported": "Treble wird nicht unterstützt",
  "inconclusive": "weitere Prüfung erforderlich",
}
VERSION_LABELS = {
  "cross_version_possible": "Neuere Android-Versionen kommen laut Vendor-Linker infrage",
  "same_android_only": "Dieselbe Android-Version laut Vendor-Linker",
  "unknown": "unbekannt",
}
BOOLEAN_LABELS = {True: "ja", False: "nein", None: "unbekannt"}


def _show_rows(console: Console, rows: list[tuple[str, str | int | None]], *, title: str = "") -> None:
  if title:
    console.print(Text(title, style="bold"))
  table = Table.grid(padding=(0, 2))
  table.add_column(style="bold cyan")
  table.add_column()
  for label, value in rows:
    table.add_row(label, Text(str(value) if value is not None and value != "" else "unbekannt"))
  console.print(table)
  if title:
    console.print()


def _bootloader_rows(report: dict) -> list[tuple[str, str | int | None]]:
  rows: list[tuple[str, str | int | None]] = [
    ("Bootloader laut Android", LOCK_LABELS[report["analysis"]["bootloader_state"]]),
  ]
  if (fastboot := report.get("fastboot")) is not None:
    rows.append(("Bootloader laut Fastboot", LOCK_LABELS[fastboot["bootloader_state"]]))
  return rows


def show_summary(console: Console, report: dict) -> None:
  """Show the abbreviated result after collecting a device report."""
  gsi = report["analysis"]["gsi"]
  _show_rows(console, [
    ("Gerät", report["properties"].get("ro.product.model") or report["serial"]),
    *_bootloader_rows(report),
    ("GSI-Vorprüfung", GSI_LABELS[gsi["assessment"]]),
    ("GSI-Architektur", gsi["image_architecture"]),
  ])


def _device_rows(report: dict) -> list[tuple[str, str | int | None]]:
  properties = report["properties"]
  kernel = next(iter(report.get("details", {}).get("kernel", [])), "")
  # uname -a starts with the system name, node name, and kernel release.
  kernel_fields = kernel.split(maxsplit=3)
  if len(kernel_fields) >= 3 and kernel_fields[0] == "Linux":
    kernel = kernel_fields[2]
  return [
    ("Gerät", properties.get("ro.product.model") or report["serial"]),
    ("Firmware-Build", properties.get("ro.build.display.id")),
    ("Android-Version", properties.get("ro.build.version.release")),
    ("Installierte Android-API", report["analysis"]["gsi"]["android_sdk"]),
    ("Sicherheitspatch", properties.get("ro.build.version.security_patch")),
    ("Kernel", kernel),
    ("Board", properties.get("ro.product.board") or properties.get("ro.hardware")),
  ]


def _analysis_notes(report: dict) -> list[str]:
  analysis = report["analysis"]
  gsi = analysis["gsi"]
  notes = []
  missing = [
    label for label, field in (("Treble", "treble"), ("Start-API", "launch_sdk"), ("GSI-Architektur", "image_architecture"))
    if gsi[field] is None
  ]
  if missing:
    notes.append(f"Offene GSI-Merkmale: {', '.join(missing)}.")
  if gsi["assessment"] == "inconclusive" and gsi["launch_sdk"] is not None and gsi["launch_sdk"] < 28:
    notes.append("Das Gerät wurde vor Android 9 ausgeliefert. Die GSI-Eignung muss gerätespezifisch geprüft werden.")
  if gsi["version_policy"] == "unknown":
    notes.append("Aus dem Vendor-Linker lässt sich die Unterstützung neuerer Android-Versionen nicht ableiten.")
  if analysis["bootloader_state"] == "conflicting":
    notes.append("Die Android-Eigenschaften zum Sperrstatus widersprechen sich.")
  android_unlocked = BOOTLOADER_UNLOCKED.get(analysis["bootloader_state"])
  if gsi["bootloader_source"] == "fastboot" and android_unlocked is not None and android_unlocked != gsi["bootloader_unlocked"]:
    notes.append("Android und Fastboot melden unterschiedliche Sperrzustände. Der Fastboot-Befund hat Vorrang.")
  if gsi["bootloader_unlocked"] is False:
    notes.append("Der gemeldete Sperrstatus steht einer GSI-Installation per Fastboot entgegen.")
  elif gsi["bootloader_unlocked"] is None:
    notes.append("Der Entsperrstatus ist ungeklärt.")
  if (report.get("fastboot") or {}).get("android_reachable") is False:
    notes.append("Bei der Erfassung wurde die Rückkehr zu ADB nach dem Fastboot-Neustart nicht bestätigt.")
  return notes


def _show_notes(console: Console, report: dict) -> None:
  notes = _analysis_notes(report)
  if notes:
    console.print(Text("Hinweise zur Einordnung", style="bold"))
    for note in notes:
      console.print(Text(f"• {note}"))
    console.print()

  messages: dict[str, None] = {}
  for tool, lines in (
    ("ADB", report.get("diagnostics")),
    ("Fastboot", (report.get("fastboot") or {}).get("diagnostics")),
  ):
    if isinstance(lines, list):
      for line in lines:
        if isinstance(line, str) and line.strip():
          messages[f"{tool}: {line.strip()}"] = None
  if messages:
    console.print(Text("Meldungen der Geräteabfrage", style="bold"))
    for message in list(messages)[:5]:
      console.print(Text(message))
    if len(messages) > 5:
      console.print(Text(f"Weitere Meldungen im JSON-Bericht: {len(messages) - 5}"))
    console.print()


def show_analysis(console: Console, report: dict) -> None:
  """Present the evidence, GSI assessment, and open points in a saved report."""
  analysis = report["analysis"]
  gsi = analysis["gsi"]
  _show_rows(console, _device_rows(report), title="Gerät und Software")
  _show_rows(console, [
    *_bootloader_rows(report),
    ("Verified Boot", analysis["verified_boot_state"]),
  ], title="Bootloader und Startintegrität")
  _show_rows(console, [
    ("Ergebnis", GSI_LABELS[gsi["assessment"]]),
    ("Treble", BOOLEAN_LABELS[gsi["treble"]]),
    ("API bei Markteinführung", gsi["launch_sdk"]),
    ("GSI-Architektur", gsi["image_architecture"]),
    ("Gemeldete ABIs", ", ".join(gsi["supported_abis"]) or gsi["primary_abi"]),
    ("Versionshinweis", VERSION_LABELS[gsi["version_policy"]]),
    ("Vendor-API", gsi["vendor_sdk"]),
    ("VNDK-Version", gsi["vndk_version"]),
    ("VINTF-Ziellevel", gsi["vintf_target_level"]),
  ], title="GSI-Vorprüfung")
  _show_rows(console, [
    ("A/B-Updates", BOOLEAN_LABELS[gsi["a_b_updates"]]),
    ("Aktiver Slot", gsi["active_slot"]),
    ("Virtual A/B", BOOLEAN_LABELS[gsi["virtual_a_b"]]),
    ("Dynamische Partitionen", BOOLEAN_LABELS[gsi["dynamic_partitions"]]),
    ("System-as-Root", BOOLEAN_LABELS[gsi["system_as_root"]]),
  ], title="Partitionslayout")
  _show_notes(console, report)
