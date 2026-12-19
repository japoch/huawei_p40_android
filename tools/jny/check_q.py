"""Compare a JNY report and kernel config to local AOSP FCM 4 inputs."""
import argparse
import gzip
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET


def config(text):
    flags = dict(re.findall(r"^(CONFIG_\w+)=(.*)$", text, re.M))
    for key in re.findall(r"^# (CONFIG_\w+) is not set$", text, re.M):
        flags[key] = "n"
    return flags


def requirements(actual, base, xml):
    root = ET.fromstring("<rules>" + xml + "</rules>")
    required = config(base)
    for group in root.findall("group"):
        if all(actual.get(item.findtext("key"), "n") == item.findtext("value")
               for item in group.findall("conditions/config")):
            for item in group.findall("config"):
                required[item.findtext("key")] = item.findtext("value")
    return root.find("kernel").attrib["minlts"], required


def versions(spec):
    match = re.fullmatch(r"(\d+)\.(\d+)(?:-(\d+))?", spec)
    if not match:
        raise ValueError("Unexpected HIDL version range")
    return {f"{match[1]}.{v}" for v in range(int(match[2]), int(match[3] or match[2]) + 1)}


def screen(data, matrix):
    # Package-level intersections only. Do not collapse instances into a pass/fail.
    root = ET.fromstring(matrix)
    if (root.get("level"), root.get("type"), data.get("target_level")) != ("4", "framework", 4):
        raise ValueError("Requires framework matrix level 4 and device target level 4")
    ranges = {}
    for hal in root.findall("hal"):
        if hal.get("format") == "hidl":
            name = hal.findtext("name")
            for version in hal.findall("version"):
                ranges.setdefault(name, set()).update(versions(version.text))
    for name, entries in sorted(data["hal"].items()):
        if not name.startswith("android."):
            continue
        declared = {v for values in entries.values() for v in values}
        overlap = declared.intersection(ranges.get(name, set()))
        yield name, sorted(overlap), name in ranges


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for item in ("report", "kernel_gz", "matrix", "base", "conditional"):
        p.add_argument(item, type=Path)
    args = p.parse_args()
    data = json.loads(args.report.read_text())
    actual = config(gzip.decompress(args.kernel_gz.read_bytes()).decode())
    if not actual or not data.get("kernel", "").startswith("4.14."):
        p.error("Expected a 4.14 report and non-empty kernel config")
    minimum, required = requirements(actual, args.base.read_text(), args.conditional.read_text())
    if not minimum.startswith("4.14.") or not actual.get("CONFIG_ARM64") == "y" or not required:
        p.error("Expected ARM64 and Android Q 4.14 rules")
    print("Running kernel", data["kernel"], "· framework minimum", minimum)
    print(len(required), "applicable options")
    for key, value in sorted(required.items()):
        if actual.get(key, "n") != value:
            print(key, "expected", value, "observed", actual.get(key, "absent"))
    print("\nPackage version intersections only. No instance, override or boot verdict.")
    for name, overlap, listed in screen(data, args.matrix.read_text()):
        print(name, ", ".join(overlap) or ("no overlap" if listed else "not listed"))


if __name__ == "__main__":
    main()
