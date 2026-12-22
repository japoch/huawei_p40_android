"""Interpret Android properties, GSI prerequisites, and Vendor metadata."""

from xml.etree import ElementTree

from .vintf import parse_vintf_xml


GSI_ARCHITECTURES = {
  "arm64-v8a": "arm64",
  "armeabi-v7a": "arm",
  "x86": "x86",
  "x86_64": "x86_64",
}
BOOTLOADER_UNLOCKED = {"locked": False, "relocked": False, "unlocked": True}


def _vintf_target_level(lines: list[str]) -> str | None:
  document = "\n".join(lines)
  if not document:
    return None
  try:
    manifest = parse_vintf_xml(document)
  except (ElementTree.ParseError, ValueError):
    return None
  return manifest.get("target-level") if manifest.tag == "manifest" else None


def _analyze_gsi(properties: dict[str, str], sections: dict[str, list[str]], lock_state: str) -> dict:
  boolean = {"true": True, "false": False, "1": True, "0": False}
  treble = boolean.get(properties.get("ro.treble.enabled", ""))
  supported_abis = [abi.strip() for abi in properties.get("ro.product.cpu.abilist", "").split(",") if abi.strip()]
  primary_abi = properties.get("ro.product.cpu.abi") or None
  image_abi = primary_abi or next(iter(supported_abis), "")
  architecture = GSI_ARCHITECTURES.get(image_abi)
  first_api_level = properties.get("ro.product.first_api_level", "")
  launch_sdk = int(first_api_level) if first_api_level.isdecimal() else 0

  # A newer installed OS cannot establish the factory API level. Older launches may need device-specific checks.
  assessment = "inconclusive"
  if treble is False:
    assessment = "treble_not_supported"
  elif treble is True and launch_sdk >= 28 and architecture:
    assessment = "baseline_met"

  # Multiple legacy linker configurations may disagree. Only use a consistent, explicit value.
  namespace_values = {
    value for line in sections.get("vendor_linker", [])
    if (value := boolean.get(line.rpartition("=")[2].partition("#")[0].strip())) is not None
  }
  isolated = namespace_values.pop() if len(namespace_values) == 1 else None
  return {
    "assessment": assessment,
    "treble": treble,
    "launch_sdk": launch_sdk or None,
    "primary_abi": primary_abi,
    "supported_abis": supported_abis,
    "image_architecture": architecture,
    "android_sdk": properties.get("ro.build.version.sdk") or None,
    "vendor_sdk": properties.get("ro.vendor.build.version.sdk") or None,
    "vndk_version": properties.get("ro.vndk.version") or None,
    "vendor_namespace_isolated": isolated,
    "version_policy": {True: "cross_version_possible", False: "same_android_only", None: "unknown"}[isolated],
    "a_b_updates": boolean.get(properties.get("ro.build.ab_update", "")),
    "active_slot": properties.get("ro.boot.slot_suffix") or properties.get("ro.boot.slot") or None,
    "virtual_a_b": boolean.get(properties.get("ro.virtual_ab.enabled", "")),
    "dynamic_partitions": boolean.get(properties.get("ro.boot.dynamic_partitions", "")),
    "system_as_root": boolean.get(properties.get("ro.build.system_root_image", "")),
    "vintf_target_level": _vintf_target_level(sections.get("vintf_manifest", [])),
    "bootloader_unlocked": BOOTLOADER_UNLOCKED.get(lock_state),
    "bootloader_source": "android",
  }


def analyze(properties: dict[str, str], sections: dict[str, list[str]] | None = None) -> dict:
  """Summarize reported bootloader and GSI indicators, retaining unknown values."""
  # The flash lock and AVB properties encode the same state differently. Preserve disagreements for review.
  flash_locked = {"1": "locked", "0": "unlocked"}.get(properties.get("ro.boot.flash.locked", ""))
  vbmeta_state = {"locked": "locked", "unlocked": "unlocked"}.get(
    properties.get("ro.boot.vbmeta.device_state", "")
  )
  lock_state = flash_locked or vbmeta_state or "unknown"
  if flash_locked and vbmeta_state and flash_locked != vbmeta_state:
    lock_state = "conflicting"
  return {
    "bootloader_state": lock_state,
    "verified_boot_state": properties.get("ro.boot.verifiedbootstate") or None,
    "gsi": _analyze_gsi(properties, sections or {}, lock_state),
  }


def analyze_report(report: object) -> dict:
  """Validate the input fields and recompute the analysis from a device report."""
  if not isinstance(report, dict) or not isinstance(report.get("serial"), str):
    raise ValueError("Der Gerätebericht benötigt das Textfeld serial.")
  properties = report.get("properties")
  if not isinstance(properties, dict) or not properties or not all(isinstance(value, str) for value in properties.values()):
    raise ValueError("Das Feld properties muss Android-Eigenschaften als Textwerte enthalten.")
  sections = report.get("details", {})
  if not isinstance(sections, dict) or not all(
    isinstance(lines, list) and all(isinstance(line, str) for line in lines)
    for lines in sections.values()
  ):
    raise ValueError("Das Feld details muss pro Abschnitt eine Liste von Textzeilen enthalten.")

  analysis = analyze(properties, sections)
  fastboot = report.get("fastboot")
  if fastboot is not None:
    state = fastboot.get("bootloader_state") if isinstance(fastboot, dict) else None
    if not isinstance(state, str) or (state != "unknown" and state not in BOOTLOADER_UNLOCKED):
      raise ValueError("Das Feld fastboot.bootloader_state enthält keinen gültigen Sperrstatus.")
    if state in BOOTLOADER_UNLOCKED:
      analysis["gsi"].update(bootloader_unlocked=BOOTLOADER_UNLOCKED[state], bootloader_source="fastboot")
  return analysis
