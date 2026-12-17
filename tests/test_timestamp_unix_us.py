# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

# Append the parent directory to the Python path so that the python package can be imported
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from python import repack, unpack

# (raw field bytes, header.json value)
VECTORS = [
    (bytes(8), "1970-01-01T00:00:00.0000000Z"),
    (bytes.fromhex("40420f0000000000"), "1970-01-01T00:00:01.0000000Z"),
    (bytes.fromhex("d5ebe66aaf5c0600"), "2026-09-30T08:52:22.8146770Z"),
    ((253402300799999999).to_bytes(8, "little"), "9999-12-31T23:59:59.9999990Z"),
]


class UnixMicrosecondTimestampTests(unittest.TestCase):
    def test_unpack_decodes_and_repack_encodes(self):
        for data, text in VECTORS:
            with self.subTest(text=text):
                self.assertEqual(unpack.parse_field(data, "timestamp_unix_us"), text)
                self.assertEqual(repack.encode_data(text, "timestamp_unix_us", 8), data)

    def test_repack_accepts_fewer_fraction_digits(self):
        for text, microseconds in (("1970-01-01T00:00:01Z", 1000000), ("1970-01-01T00:00:00.5Z", 500000),
                                   ("2026-09-30T08:52:22.814677Z", 1790758342814677)):
            with self.subTest(text=text):
                self.assertEqual(repack.encode_data(text, "timestamp_unix_us", 8), microseconds.to_bytes(8, "little"))

    def test_unpack_rejects_invalid_bytes(self):
        for data in (bytes(7), bytes(9), (253402300800000000).to_bytes(8, "little"), b"\xff" * 8):
            with self.subTest(data=data.hex()), self.assertRaises(ValueError):
                unpack.parse_field(data, "timestamp_unix_us")

    def test_repack_rejects_values_that_cannot_be_encoded(self):
        for text in ("2026-09-30 08:52:22.8146770Z", "2026-09-30T08:52:22.8146770", "2026-09-30T08:52:22.81467700Z",
                     "2026-02-30T08:52:22.0000000Z", "2026-09-30T08:52:22.8146775Z", "1969-12-31T23:59:59.9999990Z"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                repack.encode_data(text, "timestamp_unix_us", 8)
        with self.assertRaises(ValueError):
            repack.encode_data(VECTORS[2][1], "timestamp_unix_us", 4)

    def test_unpack_and_repack_round_trip_package(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        spec = {
            "PackageHeaderInformation": {"PackageBuildTime": {"length": 8, "data_type": "timestamp_unix_us"}},
            "ComponentImageInformationArea": {
                "ComponentImageCount": {"length": 2, "data_type": "int"},
                "ComponentImageInformation": {
                    "count": "ComponentImageCount",
                    "ComponentIdentifier": {"length": 2, "data_type": "hex-le"},
                    "ComponentLocationOffset": {"length": 4, "data_type": "int"},
                    "ComponentSize": {"length": 4, "data_type": "int"},
                    "ComponentVersionStringLength": {"length": 1, "data_type": "int"},
                    "ComponentVersionString": {"length": "ComponentVersionStringLength", "data_type": "ASCII"},
                },
            },
            "PackageHeaderChecksum": {"length": 4, "data_type": "int"},
        }
        (root / "unix_us_spec.json").write_text(json.dumps(spec))
        # 24-byte header + 4-byte checksum, so the image starts at offset 28 (0x1c)
        header = VECTORS[2][0] + bytes.fromhex("0100 0100 1c000000 05000000 03") + b"1.0"
        package = header + zlib.crc32(header).to_bytes(4, "little") + b"IMAGE"
        (root / "package.fwpkg").write_bytes(package)

        # main() joins the spec name onto the relative "spec" folder, which an absolute path overrides
        spec_name = str(root / "unix_us_spec")
        # unpack accumulates the header bytes for its checksum in a module global
        with mock.patch.object(unpack, "header_checksum_data", b""), contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(unpack.main(str(root / "package.fwpkg"), None, spec_name, False))
            header_json = json.loads((root / "unpack" / "header.json").read_text())
            repack.main(str(root / "unpack"), None, spec_name)

        self.assertEqual(header_json["PackageHeaderInformation"]["PackageBuildTime"], VECTORS[2][1])
        self.assertEqual((root / "repack" / "repacked_data.fwpkg").read_bytes(), package)


if __name__ == "__main__":
    unittest.main()
