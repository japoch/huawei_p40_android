"""Collect the device report through a single ADB shell session."""

from .analysis import analyze
from .commands import DeviceReportError, run_tool
from .vintf import VINTF_SOURCES


# Send a single batch to the Android shell, including over a remote ADB server.
ADB_REPORT_SCRIPT = rb"""echo "=== PROPERTIES ==="
for key in \
  ro.product.model ro.product.device ro.product.board ro.product.manufacturer ro.hardware \
  ro.boot.hardware ro.boot.product.hardware.sku ro.bootloader \
  ro.build.display.id ro.build.fingerprint ro.build.version.release \
  ro.build.version.sdk ro.build.version.security_patch ro.product.first_api_level \
  ro.boot.veritymode ro.boot.verifiedbootstate ro.boot.flash.locked \
  ro.boot.vbmeta.device_state ro.treble.enabled ro.product.cpu.abi \
  ro.product.cpu.abilist ro.vndk.version ro.vendor.build.version.sdk \
  ro.build.ab_update ro.boot.slot_suffix ro.boot.slot ro.virtual_ab.enabled \
  ro.boot.dynamic_partitions ro.build.system_root_image
do
  if value=$(getprop "$key"); then
    printf '%s=%s\n' "$key" "$value"
  fi
done

echo "=== KERNEL ==="
uname -a
cat /proc/version

echo "=== PARTITIONS ==="
if [ -d /dev/block/by-name/ ]; then
  ls -l /dev/block/by-name/
else
  ls -l /dev/block/bootdevice/by-name/
fi
cat /proc/partitions

echo "=== MOUNTS ==="
mount

echo "=== FILESYSTEMS ==="
df -h /system /vendor

echo "=== VINTF ==="
ls -l /vendor/etc/vintf/

echo "=== VINTF_MANIFEST ==="
for manifest in /vendor/etc/vintf/manifest.xml /vendor/manifest.xml; do
  if [ -r "$manifest" ]; then
    cat "$manifest"
    break
  fi
done

echo "=== VINTF_SOURCES ==="
for source in """ + " ".join(VINTF_SOURCES).encode("ascii") + rb"""; do
  if [ -r "$source" ]; then
    printf '%s\n' "$source"
  fi
done

echo "=== VENDOR_LINKER ==="
for config in /linkerconfig/ld.config.txt /system/etc/ld.config.txt /system/etc/ld.config.*.txt; do
  [ -r "$config" ] || continue
  sed -n '/^[[:space:]]*\[vendor\][[:space:]]*$/,/^[[:space:]]*\[/p' "$config" |
    grep -E '^[[:space:]]*namespace\.default\.isolated[[:space:]]*=' |
    while IFS= read -r setting; do
      printf '%s\t%s\n' "$config" "$setting"
    done
  [ "$config" != /linkerconfig/ld.config.txt ] || break
done

echo "=== COMPLETE ==="
"""


def _select_device(listing, serial):
  devices = {}
  _, header, rows = listing.partition("List of devices attached")
  if not header:
    raise DeviceReportError("ADB hat keine lesbare Geräteliste geliefert.")
  for row in rows.splitlines():
    fields = row.split(maxsplit=2)
    if len(fields) >= 2:
      name, state = fields[:2]
      if state == "no" and len(fields) == 3 and fields[2].startswith("permissions"):
        state = "no permissions"
      devices[name] = state

  if serial is not None and devices.get(serial) == "device":
    return serial

  # Automatic selection considers only ready phone transports. An explicit serial can select an emulator.
  ready = [
    name for name, state in devices.items()
    if state == "device" and not name.startswith("emulator-")
  ]
  if serial is None and len(ready) == 1:
    return ready[0]

  listed = ", ".join(f"{name} ({state})" for name, state in devices.items()) or "keine Geräte"
  if serial is not None:
    reason = f"Gerät {serial} ist nicht bereit."
  elif ready:
    reason = "Mehrere erreichbare Geräte. Das gewünschte Gerät mit --serial auswählen."
  else:
    reason = "Kein erreichbares Telefon. USB-Debugging und die Bestätigung am Gerät prüfen."
  raise DeviceReportError(f"{reason} ADB-Geräteliste: {listed}.")


def _parse_report(stdout):
  # The shell script prints this marker last, so a dropped ADB connection leaves the previous report intact.
  if not stdout.rstrip().endswith("\n=== COMPLETE ==="):
    raise DeviceReportError("Die ADB-Sitzung endete vor Abschluss der Geräteabfrage.")

  sections = {}
  section = None
  for line in stdout.splitlines():
    if line.startswith("=== ") and line.endswith(" ==="):
      section = sections.setdefault(line[4:-4].lower(), [])
    elif section is not None:
      section.append(line)

  sections.pop("complete")
  properties = dict(
    line.split("=", 1)
    for line in sections.pop("properties", [])
    if line.startswith("ro.") and "=" in line
  )
  if not any(properties.values()):
    raise DeviceReportError("Android hat keine lesbaren Geräteeigenschaften geliefert.")
  return properties, sections


def adb_command(adb: str, host: str | None, port: int) -> list[str]:
  """Build the ADB command prefix for the selected server."""
  command = [adb, "-P", str(port)]
  if host is not None:
    command.extend(("-H", host))
  return command


def collect_report(
  *, adb: str = "adb", host: str | None = None, port: int = 5037,
  serial: str | None = None, timeout: int = 30,
) -> dict:
  """Read a device report over ADB and return the evidence and its analysis."""
  command = adb_command(adb, host, port)
  listing, _ = run_tool(command, ["devices", "-l"], timeout)
  selected = _select_device(listing, serial)
  stdout, stderr = run_tool(
    command, ["-s", selected, "shell", "-T", "sh"], timeout,
    script=ADB_REPORT_SCRIPT,
  )
  properties, sections = _parse_report(stdout)
  return {
    "serial": selected,
    "properties": properties,
    "details": sections,
    "diagnostics": stderr.splitlines(),
    "analysis": analyze(properties, sections),
  }
