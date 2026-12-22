"""Summarize exported VINTF XML without contacting the device."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from html import escape
from pathlib import Path
from xml.etree import ElementTree

from .vintf import parse_vintf_xml, vintf_xml_files


HARDWARE_AREAS = {
  "audio": "Audio",
  "biometrics": "Biometrie",
  "bluetooth": "Bluetooth",
  "camera": "Kamera",
  "gnss": "Satellitennavigation",
  "graphics": "Grafik",
  "light": "Licht und LEDs",
  "nfc": "NFC",
  "power": "Energieverwaltung",
  "radio": "Mobilfunk",
  "sensors": "Sensoren",
  "usb": "USB",
  "vibrator": "Vibration",
  "wifi": "WLAN",
}


@dataclass(frozen=True)
class VintfDocument:
  """A manifest or compatibility matrix and its source label."""

  source: str
  root: ElementTree.Element


@dataclass(frozen=True)
class VintfReport:
  """Generated Markdown and the counts shown in the CLI."""

  markdown: str
  manifests: int
  matrices: int
  hardware_areas: int


def _read_export(path: Path, export: str, notes: list[str]) -> list[VintfDocument]:
  base = path.parent.resolve()
  reference = Path(export)
  documents: list[VintfDocument] = []
  try:
    if reference.anchor:
      raise ValueError("Exportpfad muss relativ zum JSON-Bericht sein.")
    directory = (base / reference).resolve(strict=True)
    if directory == base or not directory.is_relative_to(base):
      raise ValueError("Exportpfad muss auf einen Unterordner neben dem JSON-Bericht zeigen.")
    if not directory.is_dir():
      raise ValueError("Exportpfad bezeichnet keinen Ordner.")
    files = vintf_xml_files(directory)
  except (OSError, RuntimeError, ValueError) as error:
    notes.append(f"VINTF-Export {export}: {error}")
    return documents

  if not files:
    notes.append(f"VINTF-Export {export} enthält keine XML-Dateien.")
  for file in files:
    source = file.relative_to(directory).as_posix()
    try:
      root = parse_vintf_xml(file.read_text(encoding="utf-8-sig"))
    except (OSError, ElementTree.ParseError, ValueError) as error:
      notes.append(f"{source}: {error}")
      continue
    documents.append(VintfDocument(source, root))
  return documents


def _text(element: ElementTree.Element, pattern: str) -> list[str]:
  return [value for child in element.findall(pattern) if (value := (child.text or "").strip())]


def _disabled(hal: ElementTree.Element) -> bool:
  return hal.get("override") == "true" and hal.find("version") is None and hal.find("fqname") is None


def _hal_rows(documents: list[VintfDocument], *, matrix: bool = False) -> list[tuple[str, ...]]:
  rows = []
  for document in documents:
    for hal in document.root.findall("hal"):
      if not (name := hal.findtext("name", "").strip()):
        continue
      format_name = hal.get("format", "hidl")
      fqnames = _text(hal, "fqname")
      versions = _text(hal, "version")
      versions.extend(fqname.split("::", 1)[0][1:] for fqname in fqnames if fqname.startswith("@") and "::" in fqname)
      interfaces = fqnames.copy()
      for interface in hal.findall("interface"):
        interface_name = interface.findtext("name", "").strip()
        if interface_name:
          instances = [f"{interface_name}/{name}" for name in _text(interface, "instance")]
          instances.extend(f"{interface_name}/{pattern} (Regex)" for pattern in _text(interface, "regex-instance"))
          interfaces.extend(instances or [interface_name])

      if matrix:
        flag = hal.get("optional", "")
      else:
        flag = hal.findtext("transport", "").strip()
        if hal.get("override") == "true":
          override = "deaktiviert" if _disabled(hal) else "Override"
          flag = f"{flag}, {override}" if flag else override
      rows.append((
        name, format_name, ", ".join(dict.fromkeys(versions)), ", ".join(dict.fromkeys(interfaces)), flag,
        document.root.get("type", ""), document.source,
      ))
  return sorted(rows, key=lambda row: (row[0], row[-1]))


def _hardware_rows(manifests: list[VintfDocument]) -> list[tuple[str, str]]:
  areas: dict[str, set[str]] = defaultdict(set)
  for document in manifests:
    if document.root.get("type") == "device":
      for hal in document.root.findall("hal"):
        name = hal.findtext("name", "").strip()
        if name and not _disabled(hal):
          feature = name.partition(".hardware.")[2].split(".", 1)[0]
          areas[HARDWARE_AREAS.get(feature, feature or "Weitere Geräte-HALs")].add(name)
  return [(area, ", ".join(sorted(names))) for area, names in sorted(areas.items())]


def _cell(value: str) -> str:
  text = escape(" ".join(value.splitlines()), quote=False)
  return text.replace("|", "&#124;").replace("[", "&#91;").replace("]", "&#93;").replace("`", "&#96;") or "–"


def _table(title: str, headers: tuple[str, ...], rows: Sequence[tuple[str, ...]]) -> list[str]:
  lines = [f"## {title}", ""]
  if not rows:
    return [*lines, "Keine Einträge im ausgewerteten Export.", ""]
  lines.extend(("| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"))
  lines.extend("| " + " | ".join(_cell(value) for value in row) + " |" for row in rows)
  return [*lines, ""]


def _document_rows(documents: list[VintfDocument]) -> list[tuple[str, ...]]:
  return [
    (
      document.source,
      document.root.tag,
      document.root.get("type", ""),
      document.root.get("target-level") or document.root.get("level", ""),
      ", ".join(dict.fromkeys(
        version for kernel in document.root.findall("kernel") if (version := kernel.get("version"))
      )),
    )
    for document in documents
  ]


def build_vintf_report(path: Path, report: dict) -> VintfReport | None:
  """Build a VINTF inventory from the report's local export or embedded manifest."""
  notes: list[str] = []
  export = report.get("vintf_export")
  documents = _read_export(path, export, notes) if isinstance(export, str) and export else []
  inline = report.get("details", {}).get("vintf_manifest", [])
  if inline and not any(doc.root.tag == "manifest" and doc.root.get("type") == "device" for doc in documents):
    source = "details.vintf_manifest im JSON-Bericht"
    try:
      documents.append(VintfDocument(source, parse_vintf_xml("\n".join(inline))))
    except (ElementTree.ParseError, ValueError) as error:
      notes.append(f"{source}: {error}")
  if not documents and not notes:
    return None

  manifests = [doc for doc in documents if doc.root.tag == "manifest"]
  matrices = [doc for doc in documents if doc.root.tag == "compatibility-matrix"]
  hardware = _hardware_rows(manifests)
  declared = _hal_rows(manifests)
  requirements = _hal_rows(matrices, matrix=True)
  properties = report["properties"]
  lines = [
    "# VINTF-Bericht",
    "",
    f"**Gerät** {_cell(properties.get('ro.product.model') or report['serial'])}",
    f"**Firmware-Build** {_cell(properties.get('ro.build.display.id', ''))}",
    f"**Hardware-Plattform** {_cell(properties.get('ro.hardware') or properties.get('ro.product.board', ''))}",
    f"**XML-Export** {_cell(export if isinstance(export, str) else '')}",
    "",
    f"**Manifeste** {len(manifests)} · **Matrizen** {len(matrices)} · **HAL-Deklarationen** {len(declared)}",
    "",
    "Hardwarebereiche ergeben sich aus den deklarierten Geräte-HALs. "
    "Für einen vollständigen Abgleich gelten die [AOSP-VINTF-Regeln](https://source.android.com/docs/core/architecture/vintf/match-rules).",
    "",
  ]
  lines.extend(_table("Hardwarebereiche", ("Bereich", "Deklarierte Pakete"), hardware))
  lines.extend(_table("VINTF-Dateien", ("Datei", "Typ", "Seite", "FCM-Level", "Kernelversionen"), _document_rows(documents)))
  lines.extend(_table("Deklarierte HALs", (
    "Paket", "Format", "Versionen", "Schnittstellen und Instanzen", "Transport / Override", "Seite", "Quelle",
  ), declared))
  lines.extend(_table("HAL-Anforderungen der Matrizen", (
    "Paket", "Format", "Versionsbereiche", "Schnittstellen und Instanzen", "Optional (XML)", "Seite", "Quelle",
  ), requirements))
  if notes:
    lines.extend(["## Hinweise zur Auswertung", "", *(f"- {_cell(note)}" for note in notes), ""])
  return VintfReport("\n".join(lines), len(manifests), len(matrices), len(hardware))
