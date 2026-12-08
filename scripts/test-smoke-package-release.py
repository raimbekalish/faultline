#!/usr/bin/env python3
"""Test runtime admission without relying on the test machine's architecture."""

import ctypes
import errno
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("smoke", Path(__file__).with_name("smoke-package-release.py"))
smoke = importlib.util.module_from_spec(spec)
spec.loader.exec_module(smoke)


class RuntimeTests(unittest.TestCase):
    def classify(self, system, machine, target, *, translated=False, emulated=False):
        with patch.object(smoke.platform, "system", return_value=system), \
             patch.object(smoke.platform, "machine", return_value=machine), \
             patch.object(smoke, "darwin_process_is_translated", return_value=translated) as detect:
            label = smoke.runtime_label(target, emulated)
            if system == "Linux":
                detect.assert_not_called()
            return label

    def test_native_macos_arm64(self):
        self.assertEqual(self.classify("Darwin", "arm64", "darwin/arm64"), "native")

    def test_native_macos_amd64(self):
        self.assertEqual(self.classify("Darwin", "x86_64", "darwin/amd64"), "native")

    def test_rosetta_requires_explicit_emulated(self):
        with self.assertRaisesRegex(ValueError, "Rosetta.*--emulated"):
            self.classify("Darwin", "x86_64", "darwin/amd64", translated=True)
        self.assertEqual(self.classify("Darwin", "x86_64", "darwin/amd64", translated=True, emulated=True),
                         "emulated")

    def test_native_python_can_run_configured_emulation(self):
        self.assertEqual(self.classify("Darwin", "arm64", "darwin/amd64", emulated=True), "emulated")

    def test_linux_preserves_native_and_explicit_emulation(self):
        self.assertEqual(self.classify("Linux", "x86_64", "linux/amd64"), "native")
        self.assertEqual(self.classify("Linux", "aarch64", "linux/arm64"), "native")
        self.assertEqual(self.classify("Linux", "aarch64", "linux/amd64", emulated=True), "emulated")

    def test_unsupported_combinations(self):
        for system, machine, target, emulated in (
            ("Darwin", "arm64", "darwin/amd64", False),
            ("Darwin", "arm64", "linux/arm64", True),
            ("Linux", "riscv64", "linux/riscv64", False),
            ("Windows", "amd64", "windows/amd64", False),
        ):
            with self.subTest(target=target, host=(system, machine)), self.assertRaisesRegex(ValueError, "not executed"):
                self.classify(system, machine, target, emulated=emulated)
        with self.assertRaisesRegex(ValueError, "use native ARM64 Python"):
            self.classify("Darwin", "x86_64", "darwin/arm64", translated=True, emulated=True)

    def test_detection_error_does_not_become_native_or_emulated(self):
        with patch.object(smoke.platform, "system", return_value="Darwin"), \
             patch.object(smoke.platform, "machine", return_value="arm64"), \
             patch.object(smoke, "darwin_process_is_translated", side_effect=OSError(errno.EIO, "uncertain")):
            for emulated in (False, True):
                with self.assertRaisesRegex(OSError, "uncertain"):
                    smoke.runtime_label("darwin/arm64", emulated)


class SysctlTests(unittest.TestCase):
    def probe(self, result=0, error=0, value=0, size=ctypes.sizeof(ctypes.c_int)):
        def sysctl(name, out, length, new_value, new_length):
            self.assertEqual((name, new_value, new_length), (b"sysctl.proc_translated", None, 0))
            self.assertEqual(ctypes.cast(length, ctypes.POINTER(ctypes.c_size_t))[0], ctypes.sizeof(ctypes.c_int))
            ctypes.cast(out, ctypes.POINTER(ctypes.c_int))[0] = value
            ctypes.cast(length, ctypes.POINTER(ctypes.c_size_t))[0] = size
            ctypes.set_errno(error)
            return result

        with patch.object(smoke.ctypes, "CDLL") as library:
            library.return_value.sysctlbyname = sysctl
            return smoke.darwin_process_is_translated()

    def test_valid_values_and_documented_missing_flag(self):
        self.assertFalse(self.probe(value=0))
        self.assertTrue(self.probe(value=1))
        self.assertFalse(self.probe(result=-1, error=errno.ENOENT))

    def test_other_system_errors_and_missing_symbol(self):
        with self.assertRaises(OSError) as raised:
            self.probe(result=-1, error=errno.EPERM)
        self.assertEqual(raised.exception.errno, errno.EPERM)
        with patch.object(smoke.ctypes, "CDLL", return_value=object()), self.assertRaisesRegex(OSError, "cannot query"):
            smoke.darwin_process_is_translated()

    def test_bad_size_and_value(self):
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.probe(size=1)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            self.probe(value=2)


if __name__ == "__main__":
    unittest.main()
