#!/usr/bin/env python3
"""Packaging checks. Build the fixture generator, leaving CLI execution to the smoke test."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import tarfile
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("packager", Path(__file__).with_name("package-release.py"))
packager = importlib.util.module_from_spec(spec)
spec.loader.exec_module(packager)


class Packaging(unittest.TestCase):
    def test_quickstart_and_metadata_in_both_package_variants(self):
        go = os.environ.get("FAULTLINE_GO", "go")
        host = "/".join(packager.run(go, "env", "GOHOSTOS", "GOHOSTARCH").splitlines())
        quickstart = packager.quickstart_files(go, host)
        self.assertEqual(quickstart, packager.quickstart_files(go, host))
        prefix = "examples/offline-gate/"
        self.assertEqual(set(quickstart), {prefix + name for name in (
            "synthetic-sample.flb", "pass.json", "fail.json", "indeterminate.json"
        )})
        golden = packager.ROOT / "internal/contracts/testdata/v1/complete.bundle.sha256"
        self.assertEqual(hashlib.sha256(quickstart[prefix + "synthetic-sample.flb"][0]).hexdigest(),
                         golden.read_text().strip())

        epoch = 123456
        source = packager.ROOT
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fixture_root = root / "repo"
            for name in ("LICENSE", "docs/package-usage.md", "examples/latency.json", "examples/timeouts.json"):
                target = fixture_root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, target)
            dist = fixture_root / "web/dist"
            dist.mkdir(parents=True)
            (dist / "index.html").write_text("asset fixture")
            for assets in (False, True):
                component = "faultline-local" if assets else "faultline-bundle"
                with self.subTest(component=component):
                    metadata = {
                        "schema_version": 1, "component": component, "version": "0.2.0-rc.1",
                        "revision": "1" * 40, "source_epoch": epoch, "target": host,
                        "go_toolchain": "go version fixture", "cgo": assets,
                        "frontend_lock_sha256": "2" * 64 if assets else None,
                    }
                    binaries = {"faultline-bundle": b"packaging fixture"}
                    if assets:
                        binaries.update(faultline=b"CLI fixture", dashboard=b"dashboard fixture")
                    with patch.object(packager, "ROOT", fixture_root):
                        files = packager.package_files(metadata, binaries, quickstart, assets)
                    path = root / (component + ".tar.gz")
                    packager.archive(path, files, epoch)
                    with tarfile.open(path) as archive:
                        self.assertEqual(archive.getnames(), sorted(files))
                        self.assertEqual(archive.extractfile("LICENSE").read(), (source / "LICENSE").read_bytes())
                        self.assertEqual(archive.extractfile("USAGE.md").read(),
                                         (source / "docs/package-usage.md").read_bytes())
                        self.assertEqual(json.load(archive.extractfile("VERSION.json")), metadata)
                        for name, (data, _) in quickstart.items():
                            self.assertEqual(archive.getmember(name).mode, 0o644)
                            self.assertEqual(archive.extractfile(name).read(), data)
                        self.assertEqual(archive.getmember("faultline-bundle").mode, 0o755)
                        rows = (line.split("  ", 1) for line in
                                archive.extractfile("SHA256SUMS").read().decode("ascii").splitlines())
                        self.assertEqual({name: digest for digest, name in rows}, {
                            name: hashlib.sha256(archive.extractfile(name).read()).hexdigest()
                            for name in archive.getnames() if name != "SHA256SUMS"
                        })

    def test_archive_determinism_and_contents(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            files = {"bin": (b"synthetic executable fixture", 0o755), "LICENSE": (b"fixture", 0o644)}
            packager.archive(d / "a.tar.gz", files, 123456)
            packager.archive(d / "b.tar.gz", files, 123456)
            self.assertEqual((d / "a.tar.gz").read_bytes(), (d / "b.tar.gz").read_bytes())
            with tarfile.open(d / "a.tar.gz") as t:
                self.assertEqual(t.getnames(), ["LICENSE", "bin"])
                self.assertTrue(all(m.isfile() and m.uid == 0 and m.mtime == 123456 for m in t))
                self.assertEqual(t.getmember("bin").mode, 0o755)
            with self.assertRaises(FileExistsError):
                packager.archive(d / "a.tar.gz", files, 123456)
            with self.assertRaises(ValueError):
                packager.archive(d / "bad.tar.gz", {"../bad": (b"", 0o644)}, 0)

    def test_publish_never_replaces_and_failed_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            stage = d / "stage"
            stage.mkdir()
            (stage / "a").write_bytes(b"archive")
            out = d / "out"
            packager.publish(stage, out)
            with self.assertRaises(FileExistsError):
                packager.publish(stage, out)
            self.assertEqual((out / "a").read_bytes(), b"archive")
            # A non-file source causes link failure after a prior publication.
            (stage / "z-directory").mkdir()
            with self.assertRaises(OSError):
                packager.publish(stage, d / "failed")
            self.assertFalse((d / "failed").exists())


if __name__ == "__main__":
    unittest.main()
