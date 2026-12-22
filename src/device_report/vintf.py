"""Export Android VINTF manifests and compatibility matrices."""

from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from .commands import DeviceReportError, run_tool


VINTF_SUMMARY_NAME = "vintf.txt"
VINTF_SOURCES = (
  "/vendor/etc/vintf",
  "/odm/etc/vintf",
  "/system/etc/vintf",
  "/system_ext/etc/vintf",
  "/product/etc/vintf",
  "/vendor/manifest.xml",
  "/vendor/compatibility_matrix.xml",
  "/odm/etc/manifest.xml",
  "/system/manifest.xml",
  "/system/compatibility_matrix.xml",
)


def vintf_xml_files(directory: Path) -> list[Path]:
  """Return the exported XML files in a stable order."""
  return sorted(
    file for file in directory.rglob("*")
    if file.suffix.lower() == ".xml" and not file.is_symlink() and file.is_file()
  )


def parse_vintf_xml(document: str) -> ElementTree.Element:
  """Read a VINTF XML document with entity declarations excluded."""
  if "<!DOCTYPE" in document:
    raise ValueError("VINTF-XML mit DOCTYPE wird übersprungen.")
  root = ElementTree.fromstring(document)
  if root.tag not in ("manifest", "compatibility-matrix"):
    raise ValueError(f"Unbekannter VINTF-Dokumenttyp: {root.tag}.")
  return root


def write_vintf_summary(directory: Path, *, published_root: Path | None = None) -> Path:
  """Combine exported VINTF XML files with headers containing their final paths."""
  separator = "=" * 40
  root = (published_root or directory).resolve()
  summary = directory / VINTF_SUMMARY_NAME
  with summary.open("w", encoding="utf-8", newline="\n") as output:
    for file in vintf_xml_files(directory):
      contents = file.read_text(encoding="utf-8-sig", errors="replace")
      full_name = root / file.relative_to(directory)
      output.write(f"\n{separator}\nFILE: {full_name}\n{separator}\n")
      output.write(contents)
      if contents and not contents.endswith("\n"):
        output.write("\n")
  return summary


def export_vintf(
  adb: list[str], available_sources: list[str], report_path: Path, timeout: int,
) -> Path | None:
  """Copy available VINTF files to a fresh snapshot beside the JSON report."""
  available = set(available_sources)
  sources = [source for source in VINTF_SOURCES if source in available]
  if not sources:
    return None

  export_root = report_path.with_name(f"{report_path.name}.vintf")
  export_root.mkdir(parents=True, exist_ok=True)
  # Stage the snapshot before publishing it so reports never reference a half-copied tree.
  with TemporaryDirectory(prefix=".capture-", dir=export_root) as temporary:
    temporary_path = Path(temporary)
    staging = temporary_path / "files"
    for source in sources:
      destination = staging / source.lstrip("/")
      destination.parent.mkdir(parents=True, exist_ok=True)
      run_tool(adb, ["pull", source, str(destination)], timeout)
      if not destination.exists():
        raise DeviceReportError(f"ADB hat {source} nicht lokal abgelegt.")
    snapshot = export_root / temporary_path.name.removeprefix(".")
    write_vintf_summary(staging, published_root=snapshot)
    return staging.rename(snapshot)
