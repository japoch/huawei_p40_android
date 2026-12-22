"""Verify firmware selection and verified downloads using a simulated server."""

import json
from hashlib import md5, sha256
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest

from src import device_report
from src.device_report import firmware


PAYLOAD = b"Example firmware package"
PAYLOAD_MD5 = md5(PAYLOAD, usedforsecurity=False).hexdigest()
PACKAGE = {
  "model": "JNY-LX1",
  "sku": "JNY-L21",
  "build": "JNY-L21 12.0.0.289(C432E5R6P2)",
  "url": "https://example.invalid/firmware.zip",
  "filename": "firmware.zip",
  "sha256": sha256(PAYLOAD).hexdigest(),
}
REPORT = {
  "properties": {
    "ro.product.model": PACKAGE["model"],
    "ro.boot.product.hardware.sku": PACKAGE["sku"],
    "ro.build.display.id": PACKAGE["build"],
  },
}


@pytest.mark.parametrize("include_md5", [False, True])
def test_download_firmware_uses_config_and_reuses_verified_file(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], include_md5: bool,
) -> None:
  """The CLI resolves the exact device build and verifies it before publishing."""
  report_path = tmp_path / "device.json"
  report_path.write_text(json.dumps(REPORT), encoding="utf-8")
  catalog = tmp_path / "catalog.json"
  package = {**PACKAGE, "md5": PAYLOAD_MD5.upper()} if include_md5 else PACKAGE
  catalog.write_text(json.dumps([{**PACKAGE, "sku": "JNY-L22"}, package]), encoding="utf-8")
  output = tmp_path / "firmware"
  config = tmp_path / "cli.ini"
  config.write_text(
    f"[device_report]\noutput = {report_path}\nfirmware_catalog = {catalog}\n"
    f"firmware_output = {output}\nfirmware_timeout = 17\n",
    encoding="utf-8",
  )
  opener = Mock()
  opener.open.return_value = BytesIO(PAYLOAD)
  monkeypatch.setattr(firmware, "build_opener", Mock(return_value=opener))

  args = ["download-firmware", "--config", str(config)]
  assert device_report.main(args) == 0
  assert device_report.main(args) == 0

  saved = output / PACKAGE["sha256"] / PACKAGE["filename"]
  assert saved.read_bytes() == PAYLOAD
  assert str(saved) in capsys.readouterr().out
  opener.open.assert_called_once_with(PACKAGE["url"], timeout=17)


@pytest.mark.parametrize(("entries", "message"), [
  ([{**PACKAGE, "build": "JNY-L21 12.0.0.289(C185E5R6P2)"}], "Kein Firmware-Paket"),
  ([PACKAGE, PACKAGE], "Mehrere Firmware-Pakete"),
  ([{**PACKAGE, "url": "http://example.invalid/firmware.zip"}], "HTTPS-URL"),
  ([{**{key: value for key, value in PACKAGE.items() if key != "sha256"}, "md5": PAYLOAD_MD5}], "SHA-256-Prüfsumme"),
  ([{**PACKAGE, "md5": "invalid"}], "MD5-Prüfsumme"),
])
def test_download_firmware_requires_unambiguous_https_match(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entries: list[dict[str, str]], message: str,
) -> None:
  """Reject unsuitable catalog entries before opening a network connection."""
  catalog = tmp_path / "catalog.json"
  catalog.write_text(json.dumps(entries), encoding="utf-8")
  build_opener = Mock()
  monkeypatch.setattr(firmware, "build_opener", build_opener)

  with pytest.raises(ValueError, match=message):
    firmware.download_firmware(REPORT, catalog, tmp_path / "firmware", timeout=60)

  build_opener.assert_not_called()


def test_download_firmware_removes_unverified_payload(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  """A corrupted transfer leaves the output directory without a package or partial file."""
  catalog = tmp_path / "catalog.json"
  catalog.write_text(json.dumps([PACKAGE]), encoding="utf-8")
  opener = Mock()
  opener.open.return_value = BytesIO(b"Incomplete payload")
  monkeypatch.setattr(firmware, "build_opener", Mock(return_value=opener))
  output = tmp_path / "firmware"

  with pytest.raises(ValueError, match="SHA-256-Prüfsumme des Downloads"):
    firmware.download_firmware(REPORT, catalog, output, timeout=60)

  assert not list((output / PACKAGE["sha256"]).iterdir())


@pytest.mark.parametrize("cached", [False, True])
def test_download_firmware_checks_provided_md5(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cached: bool) -> None:
  """The optional MD5 is checked for both a new download and an existing file."""
  catalog = tmp_path / "catalog.json"
  catalog.write_text(json.dumps([{**PACKAGE, "md5": "0" * 32}]), encoding="utf-8")
  output = tmp_path / "firmware"
  destination = output / PACKAGE["sha256"] / PACKAGE["filename"]
  if cached:
    destination.parent.mkdir(parents=True)
    destination.write_bytes(PAYLOAD)
  opener = Mock()
  opener.open.return_value = BytesIO(PAYLOAD)
  monkeypatch.setattr(firmware, "build_opener", Mock(return_value=opener))

  with pytest.raises(ValueError, match="MD5-Prüfsumme"):
    firmware.download_firmware(REPORT, catalog, output, timeout=60)

  assert list(destination.parent.iterdir()) == ([destination] if cached else [])
  assert opener.open.call_count == int(not cached)
