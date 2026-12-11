# Copyright (c) Microsoft Corporation.
# Licensed under the MIT License.

import contextlib
import copy
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Append the parent directory to the Python path so that the python package can be imported
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from python import error_injection

UUID_DATA = "0x" + "ab" * 16
IANA = {"InitialDescriptorType": "IANA Enterprise ID", "InitialDescriptorLength": 4, "InitialDescriptorData": "0x137"}
INITIAL_UUID = {"InitialDescriptorType": "UUID", "InitialDescriptorLength": 16, "InitialDescriptorData": UUID_DATA}
PCI_DEVICE = {"AdditionalDescriptorType": "PCI Device ID", "AdditionalDescriptorLength": 2,
              "AdditionalDescriptorIdentifierData": "0x1234"}
ADDITIONAL_UUID = {"AdditionalDescriptorType": "UUID", "AdditionalDescriptorLength": 16,
                   "AdditionalDescriptorIdentifierData": UUID_DATA}


def device_records(*records):
    return {"FirmwareDeviceIdentificationArea": {"FirmwareDeviceIDRecords": [
        {"RecordDescriptors": copy.deepcopy(list(descriptors))} for descriptors in records]}}


class ErrorInjectionTests(unittest.TestCase):
    def test_image_error_corrupts_the_image_files_that_repack_reads(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        error_folder = Path(temp_dir.name)
        (error_folder / "unpack").mkdir()
        output_dict = {"ComponentImageInformationArea": {"ComponentImageInformation": [
            {"ComponentIdentifier": "0x10", "ComponentVersionString": "1.0", "ComponentLocationOffset": 0, "ComponentSize": 4},
            {"ComponentIdentifier": "0x20", "ComponentVersionString": "2.0", "ComponentLocationOffset": 4, "ComponentSize": 4}]}}
        error_injection.image_error(output_dict, b"AAAABBBB", error_folder)
        # bit 1 of the first byte of every image is flipped
        self.assertEqual({p.name: p.read_bytes() for p in (error_folder / "unpack").iterdir()},
                         {"0x10_1.0_image_0.bin": b"CAAA", "0x20_2.0_image_1.bin": b"@BBB"})

    def test_uuid_error_corrupts_only_a_uuid_descriptor(self):
        for records, (record, descriptor, field) in (
                (([IANA], [IANA, PCI_DEVICE, ADDITIONAL_UUID]), (1, 2, "AdditionalDescriptorIdentifierData")),
                (([INITIAL_UUID, PCI_DEVICE], [IANA]), (0, 0, "InitialDescriptorData"))):
            with self.subTest(field=field):
                output_dict, expected = device_records(*records), device_records(*records)
                with contextlib.redirect_stdout(io.StringIO()):
                    error_injection.UUID_error(output_dict)
                target = output_dict["FirmwareDeviceIdentificationArea"]["FirmwareDeviceIDRecords"][record]
                corrupted = target["RecordDescriptors"][descriptor][field]
                self.assertNotEqual(corrupted, UUID_DATA)
                expected_target = expected["FirmwareDeviceIdentificationArea"]["FirmwareDeviceIDRecords"][record]
                expected_target["RecordDescriptors"][descriptor][field] = corrupted
                self.assertEqual(output_dict, expected)

    def test_uuid_error_stops_when_there_is_no_uuid_descriptor(self):
        with self.assertRaises(SystemExit) as cm:
            error_injection.UUID_error(device_records([IANA, PCI_DEVICE]))
        self.assertEqual(cm.exception.code, "Error: The firmware package has no UUID descriptor to inject an error into. "
                                            "Pick another error type with -E.")


if __name__ == "__main__":
    unittest.main()
