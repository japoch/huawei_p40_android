"""Select and download a stock firmware package from a local catalog."""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import md5, sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener


DOWNLOAD_CHUNK_SIZE = 1024 * 1024
RESERVED_WINDOWS_NAMES = {"CON", "PRN", "AUX", "NUL"} | {
  f"{prefix}{number}" for prefix in ("COM", "LPT") for number in range(10)
}


@dataclass(frozen=True)
class FirmwarePackage:
  """The download metadata for one exact device and build."""

  url: str
  filename: str
  sha256: str
  md5: str | None = None


def _validate_url(url: str) -> None:
  parsed = urlsplit(url)
  if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.password is not None:
    raise ValueError("Das Firmware-Paket benötigt eine HTTPS-URL ohne Anmeldedaten.")


class _HttpsRedirectHandler(HTTPRedirectHandler):
  """Keep transfers on HTTPS when the package server redirects to a CDN."""

  def redirect_request(self, req, fp, code, msg, headers, newurl):  # pylint: disable=too-many-arguments,too-many-positional-arguments
    _validate_url(newurl)
    return super().redirect_request(req, fp, code, msg, headers, newurl)


def _select_package(report: Mapping[str, object], catalog_path: Path) -> FirmwarePackage:
  properties = report.get("properties")
  if not isinstance(properties, dict):
    raise ValueError("Der Gerätebericht enthält keine Android-Eigenschaften.")
  model = properties.get("ro.product.model")
  sku = properties.get("ro.boot.product.hardware.sku", "")
  build = properties.get("ro.build.display.id")
  if not all(isinstance(value, str) and value.strip() for value in (model, build)) or not isinstance(sku, str):
    raise ValueError("Der Gerätebericht benötigt Modell und vollständigen Firmware-Build.")

  catalog = json.loads(catalog_path.read_text(encoding="utf-8-sig"))
  if not isinstance(catalog, list) or not all(isinstance(entry, dict) for entry in catalog):
    raise ValueError("Der Firmware-Katalog muss eine JSON-Liste mit Paketeinträgen sein.")

  matches = [
    entry for entry in catalog
    if (entry.get("model"), entry.get("sku", ""), entry.get("build")) == (model, sku, build)
  ]
  identity = f"{model} · SKU {sku or 'unbekannt'} · {build}"
  if not matches:
    raise ValueError(f"Kein Firmware-Paket für {identity} in {catalog_path} gefunden.")
  if len(matches) > 1:
    raise ValueError(f"Mehrere Firmware-Pakete für {identity} in {catalog_path} gefunden.")

  url, filename, checksum = (matches[0].get(key) for key in ("url", "filename", "sha256"))
  if not isinstance(url, str):
    raise ValueError("Im Firmware-Eintrag fehlt die URL.")
  _validate_url(url)
  if (
    not isinstance(filename, str)
    or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", filename)
    or filename.endswith(".")
    or filename.partition(".")[0].upper() in RESERVED_WINDOWS_NAMES
  ):
    raise ValueError("Der Firmware-Eintrag benötigt einen gültigen Dateinamen ohne Verzeichnisse.")
  if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", checksum):
    raise ValueError("Der Firmware-Eintrag benötigt eine SHA-256-Prüfsumme aus 64 Hexadezimalzeichen.")
  transfer_checksum = matches[0].get("md5")
  if transfer_checksum is not None and (
    not isinstance(transfer_checksum, str) or not re.fullmatch(r"[0-9a-fA-F]{32}", transfer_checksum)
  ):
    raise ValueError("Die optionale MD5-Prüfsumme benötigt 32 Hexadezimalzeichen.")
  return FirmwarePackage(url, filename, checksum.lower(), transfer_checksum.lower() if transfer_checksum else None)


def _verify_contents(
  source: IO[bytes], package: FirmwarePackage, description: str, *, copy_to: IO[bytes] | None = None,
) -> None:
  """Verify the trusted checksum and an optional transfer checksum in one pass."""
  checksum = sha256()
  transfer_checksum = md5(usedforsecurity=False) if package.md5 is not None else None
  while chunk := source.read(DOWNLOAD_CHUNK_SIZE):
    checksum.update(chunk)
    if transfer_checksum is not None:
      transfer_checksum.update(chunk)
    if copy_to is not None:
      copy_to.write(chunk)
  if checksum.hexdigest() != package.sha256:
    raise ValueError(f"Die SHA-256-Prüfsumme {description} stimmt nicht mit dem Katalog überein.")
  if transfer_checksum is not None and transfer_checksum.hexdigest() != package.md5:
    raise ValueError(f"Die MD5-Prüfsumme {description} stimmt nicht mit dem Katalog überein.")


def _transfer(package: FirmwarePackage, destination: Path, timeout: int) -> None:
  opener = build_opener(_HttpsRedirectHandler())
  temporary = NamedTemporaryFile(mode="wb", suffix=".part", dir=destination.parent, delete=False)
  staging = Path(temporary.name)
  try:
    with temporary, opener.open(package.url, timeout=timeout) as response:
      _verify_contents(response, package, "des Downloads", copy_to=temporary.file)
    staging.replace(destination)
  finally:
    staging.unlink(missing_ok=True)


def download_firmware(report: Mapping[str, object], catalog: Path, output: Path, *, timeout: int) -> Path:
  """Save the matching package after verifying its checksum, or reuse a verified download."""
  package = _select_package(report, catalog)
  # Include the checksum in the path so packages with identical names can be downloaded independently.
  destination = output / package.sha256 / package.filename
  if destination.is_file():
    with destination.open("rb") as file:
      _verify_contents(file, package, f"der vorhandenen Datei {destination}")
    return destination

  destination.parent.mkdir(parents=True, exist_ok=True)
  _transfer(package, destination, timeout)
  return destination
