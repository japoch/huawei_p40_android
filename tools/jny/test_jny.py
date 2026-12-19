import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import check_q
import jny


class Reports(unittest.TestCase):
    def test_logical_ranges(self):
        data = jny.layout("Metadata slot count: 1\nName: system\n"
                          "0 .. 3 linear super 8\n4 .. 5 linear super 16\n"
                          "Block device table:\nPartition name: super\n"
                          "First sector: 8\nSize: 9216 bytes")
        self.assertEqual(data, {"linear_super": {"system": [[8, 4], [16, 2]]},
                                "super_bytes": 9216, "metadata_slots": 1})

    def test_invalid_ranges(self):
        for extent in ("3 .. 7 linear super 14", "4 .. 5 linear super 11",
                       "4 .. 8 zero", "4 .. 1 linear super 20"):
            with self.subTest(extent=extent), self.assertRaises(ValueError):
                jny.layout("Name: system\n0 .. 3 linear super 8\n" + extent)

    def test_bounds(self):
        with self.assertRaises(ValueError):
            jny.layout("Name: system\n0 .. 3 linear super 8\nPartition name: super\n"
                       "First sector: 8\nSize: 5632 bytes")

    def test_version_sources(self):
        data = {"hal": {}}
        jny.manifest('<manifest target-level="4"><hal><name>android.hardware.nfc</name>'
                     '<version>1.1</version></hal></manifest>', "vendor", data)
        jny.manifest('<manifest><hal override="true"><name>android.hardware.nfc</name>'
                     '<fqname>@1.2::INfc/default</fqname></hal></manifest>', "odm", data)
        self.assertEqual(data["target_level"], 4)
        self.assertEqual(data["hal"]["android.hardware.nfc"],
                         {"vendor": ["1.1"], "odm override": ["1.2"]})

    def test_registered_only(self):
        text = ("| All binderized services\nandroid.hardware.nfc@1.2::INfc/secret\n"
                "| All available passthrough implementations\nandroid.foo@1.0::IFoo/default\n")
        self.assertEqual(jny.registered(text), {"android.hardware.nfc": ["1.2"]})

    def test_reject_unrelated_or_missing_phone(self):
        for model in ("", "OTHER"):
            with patch.object(jny, "read", return_value=model), self.assertRaises(ValueError):
                jny.collect()

    def test_allowlisted_fields_and_fallback(self):
        responses = {
            "getprop ro.product.model": "JNY-LX1",
            "getprop ro.boot.product.hardware.sku": "x; echo SECRET",
            "ls -l /dev/block/bootdevice/by-name/": "lrwxrwxrwx boot -> /dev/block/sdd44",
            "cat /proc/mounts": "/dev/block/dm-0 / erofs ro,seclabel 0 0\nx /data/SECRET ext4 rw 0 0",
        }
        with patch.object(jny, "read", side_effect=lambda cmd, **kw: responses.get(cmd, "")) as read:
            data = jny.collect()
        self.assertNotIn("SECRET", json.dumps(data) + jny.report(data))
        self.assertEqual(data["block_links"], {"boot": "sdd44"})
        self.assertIn("Registered HIDL services unavailable", data["warnings"])
        for call in read.call_args_list:
            cmd = call.args[0]
            self.assertNotIn("SECRET", cmd)
            self.assertNotIn("serial", cmd)
            self.assertNotEqual("getprop", cmd)

    def test_diff(self):
        with tempfile.TemporaryDirectory() as folder:
            left, right = [Path(folder) / p for p in ("a", "b")]
            left.write_text('{"schema":1,"block_links":{"system":"dm-1"}}')
            right.write_text('{"schema":1,"block_links":{"system":"dm-2"}}')
            self.assertFalse(jny.compare(left, right))
            right.write_text('{"schema":1,"block_links":{"vendor":"dm-1"}}')
            self.assertIn("vendor", jny.compare(left, right))

    def test_kernel_conditions(self):
        xml = ('<kernel minlts="4.14.105"/><group><conditions><config>'
               '<key>CONFIG_ARM64</key><value>y</value></config></conditions>'
               '<config><key>CONFIG_COMPAT</key><value>y</value></config></group>')
        flags = check_q.config("CONFIG_ARM64=y\n# CONFIG_FOO is not set")
        self.assertEqual(flags["CONFIG_FOO"], "n")
        self.assertEqual(check_q.requirements(flags, "", xml)[1], {"CONFIG_COMPAT": "y"})
        self.assertEqual(check_q.requirements({}, "", xml)[1], {})

    def test_matrix(self):
        data = {"target_level": 4, "hal": {"android.hardware.wifi": {"vendor": ["1.2"]}}}
        xml = ('<compatibility-matrix type="framework" level="4"><hal format="hidl">'
               '<name>android.hardware.wifi</name><version>1.0-3</version></hal>'
               '</compatibility-matrix>')
        self.assertEqual(list(check_q.screen(data, xml)), [("android.hardware.wifi", ["1.2"], True)])
        data["target_level"] = 5
        with self.assertRaises(ValueError):
            list(check_q.screen(data, xml))


if __name__ == "__main__":
    unittest.main()
