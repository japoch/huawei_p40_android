"""Verify the offline inventory of Android VINTF declarations."""

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from src import device_report


DEVICE_MANIFEST = """<manifest type="device" target-level="4">
  <hal format="hidl">
    <name>android.hardware.camera.provider</name>
    <transport>hwbinder</transport>
    <fqname>@2.5::ICameraProvider/legacy/0</fqname>
  </hal>
  <hal format="aidl">
    <name>android.hardware.audio.core</name>
    <version>1</version>
    <interface><name>IModule</name><instance>default</instance></interface>
  </hal>
  <hal override="true"><name>android.hardware.nfc</name></hal>
</manifest>"""

FRAMEWORK_MATRIX = """<compatibility-matrix type="framework" level="4">
  <hal format="aidl" optional="true">
    <name>android.hardware.usb</name>
    <version>1-2</version>
    <interface><name>IUsb</name><regex-instance>port[0-9]+</regex-instance></interface>
  </hal>
  <kernel version="5.10.66" />
</compatibility-matrix>"""


def test_analyze_writes_vintf_inventory_from_export(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
  """The report distinguishes available declarations from matrix requirements."""
  capture = tmp_path / "capture"
  vendor = capture / "vendor/etc/vintf"
  system = capture / "system/etc/vintf"
  vendor.mkdir(parents=True)
  system.mkdir(parents=True)
  (vendor / "manifest.xml").write_text(DEVICE_MANIFEST, encoding="utf-8")
  (system / "compatibility_matrix.4.xml").write_text(FRAMEWORK_MATRIX, encoding="utf-8")
  (vendor / "broken.xml").write_text("<manifest", encoding="utf-8")
  input_path = tmp_path / "phone.json"
  original = json.dumps({
    "serial": "phone-1",
    "properties": {"ro.product.model": "Example phone"},
    "vintf_export": "capture",
  })
  input_path.write_text(original, encoding="utf-8")
  run = Mock()
  monkeypatch.setattr(subprocess, "run", run)

  assert device_report.main(["analyze", "--input", str(input_path)]) == 0

  markdown = input_path.with_suffix(".vintf.md").read_text(encoding="utf-8")
  overview, detail = markdown.split("## VINTF-Dateien")
  assert "| Audio | android.hardware.audio.core |" in overview
  assert "| Kamera | android.hardware.camera.provider |" in overview
  assert "android.hardware.usb" not in overview
  assert "android.hardware.nfc" not in overview
  assert "@2.5::ICameraProvider/legacy/0" in detail
  assert "IModule/default" in detail
  assert "| android.hardware.nfc | hidl | – | – | deaktiviert |" in detail
  assert "| android.hardware.usb | aidl | 1-2 | IUsb/port&#91;0-9&#93;+ (Regex) | true |" in detail
  assert "| system/etc/vintf/compatibility_matrix.4.xml | compatibility-matrix | framework | 4 | 5.10.66 |" in detail
  assert "vendor/etc/vintf/broken.xml" in detail
  assert "Manifeste 1, Matrizen 1, Hardwarebereiche 2" in capsys.readouterr().out
  assert input_path.read_text(encoding="utf-8") == original
  run.assert_not_called()


def test_analyze_falls_back_to_embedded_vintf_manifest(tmp_path: Path) -> None:
  """An old embedded manifest remains usable when the XML export is missing."""
  input_path = tmp_path / "older.json"
  input_path.write_text(json.dumps({
    "serial": "phone-1",
    "properties": {"ro.product.model": "Example phone"},
    "details": {"vintf_manifest": DEVICE_MANIFEST.splitlines()},
    "vintf_export": "missing",
  }), encoding="utf-8")

  assert device_report.main(["analyze", "--input", str(input_path)]) == 0

  markdown = input_path.with_suffix(".vintf.md").read_text(encoding="utf-8")
  assert "details.vintf_manifest im JSON-Bericht" in markdown
  assert "VINTF-Export missing" in markdown
