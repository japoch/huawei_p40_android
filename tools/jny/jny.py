#!/usr/bin/env python3
"""Read a P40 lite over USB, or compare two local reports. Python 3.9+."""
import argparse
import difflib
import json
from pathlib import Path
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

PROPS = """ro.product.model ro.product.device ro.product.board ro.hardware
ro.board.platform ro.boot.product.hardware.sku ro.boot.product.vendor.sku
ro.build.display.id ro.build.version.emui ro.build.version.release
ro.build.version.sdk ro.product.first_api_level ro.product.cpu.abilist
ro.sf.lcd_density ro.treble.enabled ro.vndk.version ro.boot.dynamic_partitions
ro.boot.slot_suffix ro.build.ab_update ro.boot.flash.locked
ro.boot.vbmeta.device_state ro.boot.verifiedbootstate ro.boot.veritymode""".split()
NAME = r"[A-Za-z0-9_.-]{1,100}"
HAL = r"(?:android|vendor)\.[A-Za-z0-9_.]{1,120}"
MOUNTS = {"/", "/system", "/vendor", "/product", "/odm", "/hw_product", "/cust"}


def read(command, partial=False):
    # -d refuses ambiguous USB connections. Never print device lists or raw errors.
    try:
        p = subprocess.run(["adb", "-d", "shell", command], capture_output=True,
                           timeout=25, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return ""
    return p.stdout if not p.returncode or partial else ""


def layout(text):
    """Parse Android 10 lpdump. Ranges are inclusive 512-byte sectors."""
    result = {}
    for key, pattern in [
        ("super_bytes", r"Partition name: super\s+First sector: \d+\s+Size: (\d+) bytes"),
        ("metadata_slots", r"Metadata slot count: (\d+)"),
    ]:
        found = re.search(pattern, text)
        if found:
            result[key] = int(found[1])
    current = None
    extents = {}
    for line in text.splitlines():
        line = line.strip()
        name = re.fullmatch(r"Name: (" + NAME + ")", line)
        if name:
            current = name[1]
        elif line.endswith("table:"):
            current = None
        elif current and re.match(r"\d+ \.\.", line):
            match = re.fullmatch(r"(\d+) \.\. (\d+) linear super (\d+)", line)
            if not match:
                raise ValueError("Unsupported logical extent")
            start, end, offset = map(int, match.groups())
            ranges = extents.setdefault(current, [])
            if start != sum(n for _, n in ranges) or end < start:
                raise ValueError("Non-contiguous logical range")
            ranges.append([offset, end - start + 1])
    previous = 0
    for offset, count in sorted(e for ranges in extents.values() for e in ranges):
        if offset < previous or ("super_bytes" in result and
                                 (offset + count) * 512 > result["super_bytes"]):
            raise ValueError("Overlapping or out-of-bounds super extent")
        previous = offset + count
    result["linear_super"] = extents
    return result


def manifest(xml, source, data):
    """Keep evidence per source. Do not pretend to implement libvintf merging."""
    root = ET.fromstring(xml)
    level = root.get("target-level", "")
    if source == "vendor" and level.isdigit():
        data["target_level"] = int(level)
    for h in root.findall("hal"):
        name = h.findtext("name", "")
        if not re.fullmatch(HAL, name):
            continue
        versions = [v.text or "" for v in h.findall("version")]
        versions += [m[1] for q in h.findall("fqname")
                     if (m := re.match(r"@(\d+\.\d+)::", q.text or ""))]
        versions = {v for v in versions if re.fullmatch(r"\d+(?:\.\d+)?", v)}
        key = source + (" override" if h.get("override") == "true" else "")
        row = data["hal"].setdefault(name, {})
        row[key] = sorted(versions.union(row.get(key, [])))


def registered(text):
    # lshal may return nonzero despite a usable first section. Ignore passthrough
    # history, client lists, instance identifiers and process information.
    result = {}
    section = text.partition("| All binderized services")[2].split("\n|", 1)[0]
    for line in section.splitlines():
        match = re.match("(" + HAL + r")@(\d+\.\d+)::", line)
        if match:
            result.setdefault(match[1], set()).add(match[2])
    return {k: sorted(v) for k, v in result.items()}


def collect():
    warnings = []
    props = {}
    for key in PROPS:
        value = read("getprop " + key).strip()
        if value and not re.fullmatch(r"[A-Za-z0-9_.,()+ -]{1,96}", value):
            warnings.append("Omitted unexpected value for " + key)
            value = ""
        props[key] = value or None
        if key == "ro.product.model" and not re.fullmatch(r"JNY-[A-Z0-9]+", value):
            raise ValueError("Connect one authorized JNY phone via USB and check adb -d get-state")
    data = {"schema": 1, "properties": props, "hal": {}, "warnings": warnings}
    release = read("uname -r").strip()
    if match := re.match(r"^\d+\.\d+\.\d+", release):
        data["kernel"] = match[0]
    ver = props["ro.vndk.version"] or ""
    if ver.isdigit():
        config = read("cat /system/etc/ld.config." + ver + ".txt")
        config = config or read("cat /system/etc/ld.config.txt")
        section = config.partition("[vendor]")[2].split("\n[", 1)[0]
        match = re.search(r"(?m)^namespace\.default\.isolated\s*=\s*(true|false)\s*$", section)
        if match:
            data["vendor_isolated"] = match[1] == "true"
    if "vendor_isolated" not in data:
        warnings.append("Vendor namespace isolation unknown")

    links = {}
    for path in ("/dev/block/by-name/", "/dev/block/bootdevice/by-name/"):
        for line in read("ls -l " + path).splitlines():
            m = re.search(r"\s(" + NAME + r") -> /dev/block/(sd[a-z]\d+|dm-\d+|mmcblk\d+p\d+)$", line)
            if m:
                links[m[1]] = m[2]
        if links:
            break
    if not links:
        warnings.append("Partition symlinks unavailable")
    data["block_links"] = links
    data["layout"] = layout(read("lpdump"))
    if not data["layout"]["linear_super"]:
        warnings.append("No linear super extents available")
    mounts = {}
    for line in read("cat /proc/mounts").splitlines():
        fields = line.split()
        if len(fields) >= 4 and fields[1] in MOUNTS and re.fullmatch(NAME, fields[2]):
            mounts[fields[1]] = fields[2] + (" ro" if "ro" in fields[3].split(",") else " rw")
    data["mounts"] = mounts
    if not mounts:
        warnings.append("No selected mounts visible")

    for part, key in (("vendor", "vendor"), ("odm", "hardware")):
        directory = "/" + part + "/etc/vintf/"
        sku = props["ro.boot.product." + key + ".sku"] or ""
        paths = ["manifest.xml"]
        if re.fullmatch(r"[A-Za-z0-9_-]+", sku):
            paths.insert(0, "manifest_" + sku + ".xml")
        for path in paths:
            xml = read("cat " + directory + path)
            if xml:
                manifest(xml, part, data)
                data[part + "_manifest"] = path
                break
        else:
            warnings.append(part + " manifest unavailable")
        for name in read("ls -1 " + directory + "manifest/").splitlines():
            if re.fullmatch(r"[A-Za-z0-9_@.-]+\.xml", name):
                xml = read("cat " + directory + "manifest/" + name)
                if xml:
                    manifest(xml, part + " fragment", data)
                else:
                    warnings.append(part + " fragment unavailable")
    data["registered"] = registered(read("lshal list -i", partial=True))
    if not data["registered"]:
        warnings.append("Registered HIDL services unavailable")
    if read("getprop ro.product.model").strip() != props["ro.product.model"]:
        raise ValueError("USB device disconnected or changed")
    return data


def report(data):
    props = data["properties"]
    layout_data = data["layout"]
    lines = ["# JNY · USB device report"]
    if data["warnings"]:
        lines.append("")
    for warning in data["warnings"]:
        lines.append("> " + warning)
    lines += ["", "## Firmware and hardware", "", "| Property | Value |", "|---|---|"]
    for key in PROPS:
        lines.append(f"| {key} | {props[key] or '—'} |")
    for key in ("kernel", "vendor_isolated", "target_level", "vendor_manifest", "odm_manifest"):
        lines.append(f"| {key} | {data.get(key, '—')} |")
    lines += ["", "## Dynamic partitions", "",
              "Super size in bytes · " + str(layout_data.get("super_bytes", "unknown")),
              "", "Metadata slots · " + str(layout_data.get("metadata_slots", "unknown")),
              "", "| Name | Allocated MiB | Extents in super (first sector + count) |",
              "|---|---:|---|"]
    for name, ranges in sorted(layout_data["linear_super"].items()):
        size = sum(count for _, count in ranges) / 2048
        spans = ", ".join(f"{offset} + {count}" for offset, count in ranges)
        lines.append(f"| {name} | {size:g} | {spans} |")
    lines += ["", "Allocations include filesystem overhead. Metadata slots do not determine OTA slots.",
              "", "## Selected mounts", "", "| Mount | Filesystem and mode |", "|---|---|"]
    for path, fs in sorted(data["mounts"].items()):
        lines.append(f"| {path} | {fs} |")
    lines += ["", "## Block links", "",
              "Targets can change across boots. Whole-disk aliases are excluded.",
              "", "| Name | Target under /dev/block |", "|---|---|"]
    for name, target in sorted(data["block_links"].items()):
        lines.append(f"| {name} | {target} |")
    lines += ["", "## Hardware interfaces", "",
              f"{len(data['hal'])} declared names · {len(data['registered'])} registered HIDL names",
              "", "Versions are grouped by package, not by instance. Registration is a live snapshot. "
              "A dash means no observation. Passthrough and on-demand services may be absent. "
              "These results cannot establish image compatibility.",
              "", "| HAL | Declared by source | Registered versions |", "|---|---|---|"]
    for name in sorted(set(data["hal"]) | set(data["registered"])):
        declarations = data["hal"].get(name, {})
        stated = "; ".join(k + " " + ", ".join(v) for k, v in sorted(declarations.items()))
        live = ", ".join(data["registered"].get(name, []))
        lines.append(f"| `{name}` | {stated or '—'} | {live or '—'} |")
    return "\n".join(lines) + "\n"


def compare(left, right):
    def stable(path):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("schema") != 1:
            raise ValueError("Expected JNY report schema 1")
        # Ignore transient kernel numbering, retain the partition names.
        data["block_links"] = sorted(data["block_links"])
        return json.dumps(data, sort_keys=True, indent=2).splitlines(True)
    return "".join(difflib.unified_diff(stable(left), stable(right), "baseline", "candidate"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    capture = sub.add_parser("collect")
    capture.add_argument("output", type=Path, help="new directory for report.md and report.json")
    diff = sub.add_parser("compare")
    diff.add_argument("baseline", type=Path)
    diff.add_argument("candidate", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "compare":
            print(compare(args.baseline, args.candidate) or "No differences.\n", end="")
            return
        if args.output.exists():
            parser.error("Choose a new output directory to preserve earlier measurements")
        data = collect()
        args.output.mkdir(parents=True, mode=0o700)
        (args.output / "report.json").write_text(
            json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (args.output / "report.md").write_text(report(data), encoding="utf-8")
        for warning in data["warnings"]:
            print(warning, file=sys.stderr)
        print("Saved report.md and report.json in", args.output)
    except (OSError, ValueError, ET.ParseError, KeyError, TypeError, AttributeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
