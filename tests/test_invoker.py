# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SIGNATURE = b"SIGNATURE"


def build_package():
    """
    Build a minimal PLDM 1.1.0 bundle: one firmware device record with an IANA descriptor, no downstream device records,
    one component image and trailing signature data.
    """
    u16, u32 = (lambda x: x.to_bytes(2, "little")), (lambda x: x.to_bytes(4, "little"))
    release = bytes(5) + bytes([0, 0, 0, 1, 1]) + u16(2024) + bytes(1)  # 2024-01-01 00:00:00:000000 +0000
    record = bytes([1]) + u32(0) + bytes([1, 3]) + u16(0) + bytes([1]) + b"1.0" + u16(1) + u16(4) + u32(311)
    image = bytes(range(32))

    def header(image_offset):
        return (bytes(16) + bytes([2]) + u16(image_offset) + release + u16(8) + bytes([1, 3]) + b"1.0"
                + bytes([1]) + u16(2 + len(record)) + record + bytes([0])
                + u16(1) + u16(0x0A) + u16(0x10) + u32(0) + u16(0) + u16(0) + u32(image_offset) + u32(len(image))
                + bytes([1, 3]) + b"1.0")

    # the image directly follows the header and its 4-byte checksum
    image_offset = len(header(0)) + 4
    package_header = header(image_offset)
    return package_header + u32(zlib.crc32(package_header)) + image + SIGNATURE


def run_pldm(*args):
    return subprocess.run([sys.executable, str(REPO / "invoker" / "pldm.py"), *map(str, args)],
                          cwd=REPO, capture_output=True, text=True)


class InvokerTests(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        self.root = Path(temp_dir.name)
        self.package = build_package()
        self.package_path = self.root / "workspace" / "package.fwpkg"
        self.package_path.parent.mkdir()
        self.package_path.write_bytes(self.package)

    def test_unpack_and_repack_in_one_step(self):
        result = run_pldm("-F", self.package_path, "-S", "pldm_spec_1.1.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / "workspace" / "repack" / "repacked_data.fwpkg").read_bytes(), self.package)

    def test_error_injection_uses_selected_spec(self):
        result = run_pldm("-F", self.package_path, "-S", "pldm_spec_1.1.0", "-E", "signkey")
        self.assertEqual(result.returncode, 0, result.stderr)
        corrupted = (self.root / "workspace_error_signkey" / "repack" / "repacked_data.fwpkg").read_bytes()
        # signkey flips bit 1 of the first byte of the data after the last component image
        self.assertEqual(corrupted, self.package[:-len(SIGNATURE)] + bytes([SIGNATURE[0] ^ 0b10]) + SIGNATURE[1:])


if __name__ == "__main__":
    unittest.main()
