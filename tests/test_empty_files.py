# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Append the parent directory to the Python path so that the python package can be imported
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from python import repack

REPO = Path(__file__).resolve().parent.parent


class EmptyFileTests(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name)
        self.unpack_dir = self.root / "unpack"
        self.unpack_dir.mkdir()

    def test_unpack_stops_on_empty_package(self):
        package = self.root / "empty.fwpkg"
        package.write_bytes(b"")
        result = subprocess.run([sys.executable, str(REPO / "invoker" / "pldm.py"), "-F", str(package), "-N", "unpack"],
                                cwd=REPO, capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr.strip(),
                         f"Error: The firmware package file {package} is empty (0 KB). Provide a valid PLDM firmware package.")
        # the existing unpack folder was neither backed up nor replaced
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), ["empty.fwpkg", "unpack"])

    def test_repack_stops_on_empty_header_json(self):
        (self.unpack_dir / "header.json").write_bytes(b"")
        with self.assertRaises(SystemExit) as cm:
            # main() joins the spec name onto the relative "spec" folder, which an absolute path overrides
            repack.main(str(self.unpack_dir), None, str(REPO / "spec" / "pldm_spec_1.0.0"))
        self.assertIn(f"{self.unpack_dir / 'header.json'} is empty (0 KB).", cm.exception.code)

    def test_repack_stops_on_empty_component_image(self):
        (self.unpack_dir / "0x10_1.0_image_0.bin").write_bytes(b"")
        image_json = {"ComponentImageCount": 1, "ComponentImageInformation": [
            {"ComponentIdentifier": "0x10", "ComponentVersionString": "1.0", "ComponentLocationOffset": 4, "ComponentSize": 5}]}
        with self.assertRaises(SystemExit) as cm:
            repack.image_gluing(b"HDR!", image_json, None, str(self.unpack_dir))
        self.assertIn("0x10_1.0_image_0.bin is empty (0 KB). Its ComponentSize in header.json is 5 bytes.", cm.exception.code)
        # an empty image file is fine for a component whose ComponentSize is 0
        image_json["ComponentImageInformation"][0]["ComponentSize"] = 0
        self.assertEqual(repack.image_gluing(b"HDR!", image_json, None, str(self.unpack_dir)), b"HDR!")


if __name__ == "__main__":
    unittest.main()
