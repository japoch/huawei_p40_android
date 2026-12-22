"""Verify device selection, report generation, and incomplete ADB responses."""

import json
import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock
import pytest
from src import device_report


LISTING = b"List of devices attached\r\nphone-1\tdevice product:JNY-LX1\r\nemulator-5562\toffline\r\n"
REPORT = (
  b"=== PROPERTIES ===\r\n"
  b"ro.product.model=JNY_LX1\r\n"
  b"ro.boot.flash.locked=1\r\n"
  b"ro.boot.vbmeta.device_state=unlocked\r\n"
  b"ro.treble.enabled=true\r\n"
  b"ro.product.first_api_level=29\r\n"
  b"ro.build.version.sdk=30\r\n"
  b"ro.product.cpu.abilist=arm64-v8a,armeabi-v7a\r\n"
  b"=== VINTF ===\r\nmanifest.xml\r\n"
  b'=== VINTF_MANIFEST ===\r\n<manifest type="device" target-level="4" />\r\n'
  b"=== VENDOR_LINKER ===\r\n/linkerconfig/ld.config.txt\tnamespace.default.isolated = true\r\n"
  b"=== COMPLETE ===\r\n"
)


def test_embedded_adb_script_has_valid_shell_syntax() -> None:
  """Validate the script sent to Android with a POSIX shell when available."""
  shell = shutil.which("sh")
  if shell is None:
    pytest.skip("A POSIX shell is needed to check the embedded ADB script.")
  result = subprocess.run([shell, "-n"], input=device_report.ADB_REPORT_SCRIPT, capture_output=True, check=False)
  assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")


def test_cli_writes_report_for_phone_when_emulator_is_offline(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
  """An offline emulator does not interfere with reporting on the phone."""
  run = Mock(side_effect=[
    subprocess.CompletedProcess([], 0, stdout=LISTING, stderr=b""),
    subprocess.CompletedProcess([], 0, stdout=REPORT, stderr=b"df: /system: No such file\n"),
  ])
  monkeypatch.setattr(subprocess, "run", run)
  monkeypatch.chdir(tmp_path)
  output = tmp_path / "[device_report].json"
  config = tmp_path / "pc1.ini"
  config.write_text(
    f"[device_report]\nhost = pc1\nport = 5039\ntimeout = 17\noutput = {output.name}\n",
    encoding="utf-8",
  )

  assert device_report.main(["report", "--config", config.name, "--port", "5038"]) == 0

  captured = capsys.readouterr()
  assert "JNY_LX1" in captured.out
  assert "Basismerkmale erfüllt" in captured.out
  assert "arm64" in captured.out
  assert "widersprüchliche Angaben" in captured.out
  assert f"Bericht: {output.name}" in captured.out
  assert captured.err == ""
  report = json.loads(output.read_text(encoding="utf-8"))
  shell_call = run.call_args_list[-1]
  assert shell_call.args[0] == ["adb", "-P", "5038", "-H", "pc1", "-s", "phone-1", "shell", "-T", "sh"]
  assert shell_call.kwargs["timeout"] == 17
  assert b"\r\n" not in shell_call.kwargs["input"]
  assert report["serial"] == "phone-1"
  assert report["analysis"]["bootloader_state"] == "conflicting"
  gsi = report["analysis"]["gsi"]
  assert gsi["treble"] is True
  assert gsi["assessment"] == "baseline_met"
  assert gsi["launch_sdk"] == 29
  assert gsi["image_architecture"] == "arm64"
  assert gsi["version_policy"] == "cross_version_possible"
  assert gsi["vintf_target_level"] == "4"
  assert gsi["dynamic_partitions"] is None
  assert gsi["bootloader_unlocked"] is None
  assert report["details"]["vintf"] == ["manifest.xml"]
  assert report["diagnostics"] == ["df: /system: No such file"]
  assert "fastboot" not in report
  assert run.call_count == 2


def test_two_ready_phones_require_explicit_selection(monkeypatch: pytest.MonkeyPatch) -> None:
  """The report targets the requested serial when two phones are ready."""
  listing = subprocess.CompletedProcess(
    [], 0, stdout=LISTING + b"phone-2\tdevice product:other\r\n", stderr=b"",
  )
  run = Mock(side_effect=[listing, listing, subprocess.CompletedProcess([], 0, stdout=REPORT, stderr=b"")])
  monkeypatch.setattr(subprocess, "run", run)

  with pytest.raises(device_report.DeviceReportError, match="--serial"):
    device_report.collect_report()
  assert run.call_count == 1
  assert device_report.collect_report(serial="phone-2")["serial"] == "phone-2"


def test_incomplete_report_does_not_replace_existing_report(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
  """An interrupted ADB response preserves the previous report."""
  run = Mock(side_effect=[
    subprocess.CompletedProcess([], 0, stdout=LISTING, stderr=b""),
    subprocess.CompletedProcess([], 0, stdout=REPORT.removesuffix(b"=== COMPLETE ===\r\n"), stderr=b""),
  ])
  monkeypatch.setattr(subprocess, "run", run)
  output = tmp_path / "device_report.json"
  output.write_text("existing", encoding="utf-8")

  assert device_report.main(["--output", str(output)]) == 1
  assert output.read_text(encoding="utf-8") == "existing"
  assert "vor Abschluss" in capsys.readouterr().err


def test_invalid_config_stops_before_adb(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
  """Invalid configuration values produce a CLI error before any ADB command."""
  config = tmp_path / "invalid.ini"
  config.write_text("[device_report]\nport = 65536\n", encoding="utf-8")
  run = Mock()
  monkeypatch.setattr(subprocess, "run", run)

  with pytest.raises(SystemExit) as error:
    device_report.main(["--config", str(config)])
  assert error.value.code == 2
  assert "--port muss zwischen 1 und 65535 liegen" in capsys.readouterr().err
  run.assert_not_called()


def _result(stdout: bytes = b"", stderr: bytes = b"", code: int = 0) -> subprocess.CompletedProcess[bytes]:
  return subprocess.CompletedProcess([], code, stdout=stdout, stderr=stderr)


@pytest.mark.parametrize("fail_system", [False, True])
def test_report_exports_vintf_paths_to_a_local_snapshot(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], fail_system: bool,
) -> None:
  """The report links a complete VINTF snapshot or records a failed transfer."""
  payload = REPORT.replace(
    b"=== COMPLETE ===",
    b"=== VINTF_SOURCES ===\r\n/vendor/etc/vintf\r\n/system/etc/vintf\r\n/unrelated/path\r\n=== COMPLETE ===",
  )

  def run_adb(command: list[str], **_options) -> subprocess.CompletedProcess[bytes]:
    if command[-2:] == ["devices", "-l"]:
      return _result(LISTING)
    if command[-3:] == ["shell", "-T", "sh"]:
      return _result(payload)
    assert command[:-2] == ["adb", "-P", "5037", "-H", "pc1", "-s", "phone-1", "pull"]
    source, destination = command[-2:]
    partition = source.split("/")[1]
    if fail_system and partition == "system":
      return _result(stderr=b"permission denied", code=1)
    local_path = Path(destination)
    local_path.mkdir()
    (local_path / "manifest.xml").write_bytes(f'<manifest partition="{partition}" />\n'.encode())
    if partition == "vendor":
      (local_path / "compatibility_matrix.xml").write_bytes(b"<compatibility-matrix />")
      (local_path / "manifest").mkdir()
      (local_path / "manifest/fragment.xml").write_bytes(b"<manifest />\r\n")
      (local_path / "metadata.txt").write_text("extra metadata", encoding="utf-8")
    return _result()

  monkeypatch.setattr(subprocess, "run", run_adb)
  output = tmp_path / "report.json"

  assert device_report.main(["report", "--host", "pc1", "--output", str(output)]) == int(fail_system)

  report = json.loads(output.read_text(encoding="utf-8"))
  assert report["analysis"]["gsi"]["vintf_target_level"] == "4"
  captured = capsys.readouterr()
  if fail_system:
    assert "vintf_export" not in report
    assert "VINTF-Export fehlgeschlagen" in report["diagnostics"][-1]
    assert "permission denied" in captured.err
    assert not list((tmp_path / "report.json.vintf").iterdir())
  else:
    snapshot = tmp_path / report["vintf_export"]
    assert (snapshot / "vendor/etc/vintf/manifest.xml").read_bytes() == b'<manifest partition="vendor" />\n'
    assert (snapshot / "system/etc/vintf/manifest.xml").read_bytes() == b'<manifest partition="system" />\n'
    assert f"VINTF: {snapshot}" in captured.out
    assert f"VINTF-TXT: {snapshot / 'vintf.txt'}" in captured.out
    separator = "=" * 40
    entries = [
      ("system/etc/vintf/manifest.xml", '<manifest partition="system" />'),
      ("vendor/etc/vintf/compatibility_matrix.xml", "<compatibility-matrix />"),
      ("vendor/etc/vintf/manifest/fragment.xml", "<manifest />"),
      ("vendor/etc/vintf/manifest.xml", '<manifest partition="vendor" />'),
    ]
    assert (snapshot / "vintf.txt").read_text(encoding="utf-8") == "".join(
      f"\n{separator}\nFILE: {snapshot.resolve() / path}\n{separator}\n{contents}\n"
      for path, contents in entries
    )


def test_fastboot_status_uses_selected_serial_and_returns_to_adb(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
  """The Fastboot query and reboot target the selected device, even with other devices present."""
  run = Mock(side_effect=[
    _result(LISTING), _result(REPORT), _result(b"other\tfastboot\n"), _result(),
    _result(b"other\tfastboot\nfb-phone\tfastboot\n"), _result(stderr=b"unlocked: yes\n"), _result(), _result(),
  ])
  monkeypatch.setattr(subprocess, "run", run)
  output = tmp_path / "device_report.json"

  assert device_report.main(["--local", "--fastboot", "--fastboot-serial", "fb-phone", "--output", str(output)]) == 0

  report = json.loads(output.read_text(encoding="utf-8"))
  assert report["analysis"]["bootloader_state"] == "conflicting"
  assert report["analysis"]["gsi"]["bootloader_unlocked"] is True
  assert report["analysis"]["gsi"]["bootloader_source"] == "fastboot"
  assert report["fastboot"] == {
    "serial": "fb-phone", "bootloader_state": "unlocked", "source": "getvar unlocked",
    "android_reachable": True, "diagnostics": [],
  }
  assert [call.args[0] for call in run.call_args_list[2:]] == [
    ["fastboot", "devices"],
    ["adb", "-P", "5037", "-s", "phone-1", "reboot", "bootloader"],
    ["fastboot", "devices"],
    ["fastboot", "-s", "fb-phone", "getvar", "unlocked"],
    ["fastboot", "-s", "fb-phone", "reboot"],
    ["adb", "-P", "5037", "-s", "phone-1", "wait-for-device"],
  ]


@pytest.mark.parametrize("oem_reply, state, exit_code", [
  (_result(stderr=b"(bootloader) Bootloader Lock State: RELOCKED\n"), "relocked", 0),
  (_result(stderr=b"FAILED (unknown command)\n", code=1), "unknown", 1),
])
def test_huawei_fastboot_fallback_reboots_even_when_status_is_unavailable(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, oem_reply: subprocess.CompletedProcess[bytes], state: str, exit_code: int,
) -> None:
  """Huawei devices try the OEM query and return to Android on either outcome."""
  payload = REPORT.replace(b"ro.product.model=", b"ro.product.manufacturer=HUAWEI\r\nro.product.model=")
  run = Mock(side_effect=[
    _result(LISTING), _result(payload), _result(), _result(), _result(b"phone-1\tfastboot\n"),
    _result(stderr=b"FAILED (unknown variable)\n", code=1), oem_reply, _result(), _result(),
  ])
  monkeypatch.setattr(subprocess, "run", run)
  output = tmp_path / "device_report.json"

  assert device_report.main(["--local", "--fastboot", "--output", str(output)]) == exit_code

  fastboot = json.loads(output.read_text(encoding="utf-8"))["fastboot"]
  assert fastboot["bootloader_state"] == state
  assert fastboot["android_reachable"] is True
  assert run.call_args_list[6].args[0] == ["fastboot", "-s", "phone-1", "oem", "get-bootinfo"]
  assert run.call_args_list[7].args[0] == ["fastboot", "-s", "phone-1", "reboot"]


def test_fastboot_timeout_preserves_adb_report_and_avoids_other_devices(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
  """A stalled mode transition leaves the saved ADB report available."""
  run = Mock(side_effect=[
    _result(LISTING), _result(REPORT), _result(b"other\tfastboot\n"), _result(),
    subprocess.TimeoutExpired(["fastboot", "devices"], 1),
  ])
  monkeypatch.setattr(subprocess, "run", run)
  output = tmp_path / "device_report.json"

  assert device_report.main(["--local", "--fastboot", "--fastboot-timeout", "1", "--output", str(output)]) == 1

  report = json.loads(output.read_text(encoding="utf-8"))
  assert report["properties"]["ro.product.model"] == "JNY_LX1"
  assert report["fastboot"]["bootloader_state"] == "unknown"
  assert report["fastboot"]["android_reachable"] is None
  assert run.call_count == 5


def test_fastboot_rejects_lan_adb_server(monkeypatch: pytest.MonkeyPatch) -> None:
  """Fastboot cannot use a phone connected to a remote ADB server."""
  run = Mock()
  monkeypatch.setattr(subprocess, "run", run)

  with pytest.raises(SystemExit) as error:
    device_report.main(["--host", "pc1", "--fastboot"])
  assert error.value.code == 2
  run.assert_not_called()


@pytest.mark.parametrize(("treble", "launch_sdk", "assessment"), [
  ("false", "29", "treble_not_supported"),
  ("true", "27", "inconclusive"),
  ("true", "", "inconclusive"),
])
def test_gsi_assessment_uses_launch_api_and_treble(treble: str, launch_sdk: str, assessment: str) -> None:
  """The current Android version cannot stand in for the factory API level."""
  result = device_report.analyze({
    "ro.treble.enabled": treble,
    "ro.product.first_api_level": launch_sdk,
    "ro.build.version.sdk": "30",
    "ro.product.cpu.abi": "arm64-v8a",
  })["gsi"]
  assert result["assessment"] == assessment
  assert result["version_policy"] == "unknown"


def test_gsi_version_policy_requires_consistent_linker_settings() -> None:
  """An isolated vendor namespace must be reported consistently to judge version scope."""
  linker = ["/system/etc/ld.config.txt\tnamespace.default.isolated = false"]
  assert device_report.analyze({}, {"vendor_linker": linker})["gsi"]["version_policy"] == "same_android_only"
  linker.append("/system/etc/ld.config.29.txt\tnamespace.default.isolated = true")
  assert device_report.analyze({}, {"vendor_linker": linker})["gsi"]["version_policy"] == "unknown"


@pytest.mark.parametrize("use_config", [False, True])
def test_analyze_recomputes_summary_without_connecting_to_device(
  tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], use_config: bool,
) -> None:
  """The offline command reads saved evidence and leaves the input file intact."""
  report_path = tmp_path / "saved.json"
  original = json.dumps({
    "serial": "phone-1",
    "properties": {
      "ro.product.model": "Saved phone",
      "ro.build.display.id": "JNY build [sample]",
      "ro.build.version.release": "10",
      "ro.boot.flash.locked": "1",
      "ro.treble.enabled": "true",
      "ro.product.first_api_level": "29",
      "ro.product.cpu.abi": "arm64-v8a",
      "ro.boot.dynamic_partitions": "true",
    },
    "details": {
      "kernel": ["Linux localhost 4.14.117 test-build"],
      "vendor_linker": ["/linkerconfig/ld.config.txt\tnamespace.default.isolated = false"],
    },
    "diagnostics": ["df: /vendor [missing]", "df: /vendor [missing]"],
    "analysis": {"bootloader_state": "unknown"},
    "fastboot": {"bootloader_state": "unlocked"},
  })
  report_path.write_text(original, encoding="utf-8")
  run = Mock()
  monkeypatch.setattr(subprocess, "run", run)
  args = ["analyze", "--input", str(report_path)]
  if use_config:
    config = tmp_path / "offline.ini"
    config.write_text(f"[device_report]\noutput = {report_path}\nport = 65536\n", encoding="utf-8")
    args = ["analyze", "--config", str(config)]

  assert device_report.main(args) == 0

  captured = capsys.readouterr()
  assert "Saved phone" in captured.out
  assert "JNY build [sample]" in captured.out
  assert "4.14.117" in captured.out
  assert "Basismerkmale erfüllt" in captured.out
  assert "Dieselbe Android-Version laut Vendor-Linker" in captured.out
  assert "Dynamische Partitionen" in captured.out
  assert "Bootloader laut Fastboot" in captured.out
  assert "entsperrt" in captured.out
  assert "Android und Fastboot melden unterschiedliche Sperrzustände." in captured.out
  assert captured.out.count("ADB: df: /vendor [missing]") == 1
  assert captured.err == ""
  assert report_path.read_text(encoding="utf-8") == original
  run.assert_not_called()


def test_analyze_lists_missing_evidence_in_older_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
  """The analysis highlights unknown prerequisites and uncertain lock state."""
  report_path = tmp_path / "minimal.json"
  report_path.write_text('{"serial": "phone-1", "properties": {"ro.product.model": "Phone"}}', encoding="utf-8")

  assert device_report.main(["analyze", "--input", str(report_path)]) == 0

  output = capsys.readouterr().out
  assert "weitere Prüfung erforderlich" in output
  assert "Offene GSI-Merkmale: Treble, Start-API, GSI-Architektur." in output
  assert "Der Entsperrstatus ist ungeklärt." in output


@pytest.mark.parametrize("contents", ["not JSON", '[]', '{"serial": "phone-1", "properties": {"ro.treble.enabled": false}}'])
def test_analyze_rejects_invalid_report(
  tmp_path: Path, capsys: pytest.CaptureFixture[str], contents: str,
) -> None:
  """Malformed JSON and invalid report shapes are handled as CLI errors."""
  report_path = tmp_path / "invalid.json"
  report_path.write_text(contents, encoding="utf-8")

  assert device_report.main(["analyze", "--input", str(report_path)]) == 1
  assert "Fehler beim Analysieren" in capsys.readouterr().err
