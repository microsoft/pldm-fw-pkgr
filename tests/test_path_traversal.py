# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import os
import sys
import tempfile
import unittest
from pathlib import Path

# Append the parent directory to the Python path so that the python package can be imported
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from python import repack, unpack


def image_info(identifier, version, offset, size):
    return {"ComponentIdentifier": identifier, "ComponentVersionString": version,
            "ComponentLocationOffset": offset, "ComponentSize": size}


class ComponentImagePathTests(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name).resolve()
        self.unpack_dir = self.root / "work" / "unpack"
        self.unpack_dir.mkdir(parents=True)

    def test_image_extraction_keeps_images_inside_unpack_folder(self):
        image_json = {"ComponentImageCount": 3, "ComponentImageInformation": [
            image_info("0x1", r"..\..\..\pwned", 0, 4),
            image_info("0x2", "../../../pwned", 4, 4),
            image_info(str(self.root / "abs"), "1.0", 8, 4),
        ]}
        unpack.image_extraction(b"AAAABBBBCCCC", image_json, self.unpack_dir, False)

        written = sorted(p.relative_to(self.root) for p in self.root.rglob("*") if p.is_file())
        expected = ["abs_1.0_image_2.bin", "pwned_image_0.bin", "pwned_image_1.bin", "remaining_firmwareData.bin"]
        self.assertEqual(written, [Path("work", "unpack", name) for name in expected])
        self.assertEqual((self.unpack_dir / "pwned_image_0.bin").read_bytes(), b"AAAA")

    def test_repack_reads_image_from_sanitized_path(self):
        (self.unpack_dir / "pwned_image_0.bin").write_bytes(b"IMAGE")
        image_json = {"ComponentImageCount": 1,
                      "ComponentImageInformation": [image_info("0x1", "../../../pwned", 4, 5)]}
        self.assertEqual(repack.image_gluing(b"HDR!", image_json, None, str(self.unpack_dir)), b"HDR!IMAGE")

    def test_safe_file_path_rejects_degenerate_names(self):
        for name in ("", ".", "..", "0x1_a/..", "0x1_a\\.", "0x1_a/"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                unpack.safe_file_path(self.unpack_dir, name)

    def test_safe_file_path_rejects_windows_device_names(self):
        for name in ("0x1_x/COM1._image_0.bin", "0x1_x/nul .txt", "0x1_x/NUL:esc_image_0.bin", "0x1_x/AUX",
                     "0x1_x/lpt\u00b9.bin", "0x1_x/CONOUT$._image_0.bin"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                unpack.safe_file_path(self.unpack_dir, name)
        for name in ("0x1_x/COM10._image_0.bin", "0x1_x/NULL._image_0.bin", "0x1_CON._image_0.bin"):
            with self.subTest(name=name):
                self.assertEqual(unpack.safe_file_path(self.unpack_dir, name).parent, self.unpack_dir)

    @unittest.skipUnless(os.name == "nt", "drive-relative paths only exist on Windows")
    def test_safe_file_path_rejects_path_on_another_drive(self):
        other_drive = "R:" if self.root.drive.upper() == "Q:" else "Q:"
        with self.assertRaises(ValueError):
            unpack.safe_file_path(self.unpack_dir, f"0x1_x/{other_drive}pwned_image_0.bin")


if __name__ == "__main__":
    unittest.main()
