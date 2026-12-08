#!/usr/bin/env python3
"""Run the offline quickstart from a verified, locally built candidate archive."""

import argparse
import ctypes
import errno
import hashlib
import json
from pathlib import Path, PurePosixPath
import platform
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile


BINARY = "./faultline-bundle"
EXAMPLES = "examples/offline-gate"
EVIDENCE = f"{EXAMPLES}/synthetic-sample.flb"
SCENARIOS = (("pass", "PASS", 0), ("fail", "FAIL", 3), ("indeterminate", "INDETERMINATE", 4))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def checksums(path):
    entries = {}
    for line in path.read_text(encoding="ascii").splitlines():
        digest, separator, name = line.partition("  ")
        require(separator and re.fullmatch(r"[0-9a-f]{64}", digest) and name and name not in entries,
                f"invalid checksum entry in {path.name}")
        entries[name] = digest
    return entries


def extract(archive, root):
    names = set()
    with tarfile.open(archive, "r:gz") as package:
        for member in package:
            name = PurePosixPath(member.name)
            require(member.isfile() and name.parts and not name.is_absolute() and ".." not in name.parts
                    and name.as_posix() == member.name and member.name not in names
                    and member.mode in (0o644, 0o755), f"unexpected archive member: {member.name}")
            names.add(member.name)
            destination = root / member.name
            destination.parent.mkdir(parents=True, exist_ok=True)
            with package.extractfile(member) as source, destination.open("xb") as target:
                shutil.copyfileobj(source, target)
            destination.chmod(member.mode)
    return names


def invoke(root, args, expected):
    command = (BINARY, *args)
    result = subprocess.run(command, cwd=root, capture_output=True, timeout=10,
                            env={"LC_ALL": "C", "PATH": "/usr/bin:/bin"})
    require(result.returncode == expected and not result.stderr,
            f"{shlex.join(command)} exited {result.returncode}, expected {expected}: "
            f"{result.stderr.decode(errors='replace')}")
    return json.loads(result.stdout)


def darwin_process_is_translated():
    # Query this Python process. Running /usr/sbin/sysctl would query a different process.
    try:
        sysctl = ctypes.CDLL(None, use_errno=True).sysctlbyname
    except AttributeError as error:
        raise OSError("cannot query macOS process translation") from error
    sysctl.argtypes = (ctypes.c_char_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t),
                       ctypes.c_void_p, ctypes.c_size_t)
    sysctl.restype = ctypes.c_int
    translated = ctypes.c_int()
    size = ctypes.c_size_t(ctypes.sizeof(translated))
    ctypes.set_errno(0)
    result = sysctl(b"sysctl.proc_translated", ctypes.byref(translated), ctypes.byref(size), None, 0)
    if result != 0:
        error = ctypes.get_errno()
        # Apple's documented native fallback when the kernel has no translation flag.
        if result == -1 and error == errno.ENOENT:
            return False
        raise OSError(error, "cannot query macOS process translation")
    require(size.value == ctypes.sizeof(translated) and translated.value in (0, 1),
            "ambiguous macOS process translation status")
    return translated.value == 1


def runtime_label(target, emulated):
    target_os, target_arch = target.split("/")
    host_os = platform.system().lower()
    machine = platform.machine().lower()
    host_arch = {"aarch64": "arm64", "x86_64": "amd64"}.get(machine, machine)
    arches = {"amd64", "arm64"}
    require(host_os in {"linux", "darwin"} and target_os == host_os
            and {target_arch, host_arch} <= arches and (emulated or target_arch == host_arch),
            f"not executed: {target} archive on {host_os}/{host_arch}; "
            "use a matching runtime or explicit --emulated for configured same-OS emulation")
    if host_os == "darwin" and darwin_process_is_translated():
        require(host_arch == "amd64" and target_arch == "amd64",
                "use native ARM64 Python for an ARM64 archive under macOS")
        require(emulated, "Python is running under Rosetta; rerun with --emulated")
    return "emulated" if emulated else "native"


def run(archive, emulated):
    outer = checksums(archive.parent / "SHA256SUMS")
    require(sha256(archive) == outer.get(archive.name), f"outer checksum mismatch: {archive.name}")
    with tempfile.TemporaryDirectory(prefix="faultline-smoke-") as directory:
        root = Path(directory)
        names = extract(archive, root)
        inner = checksums(root / "SHA256SUMS")
        require(inner.keys() == names - {"SHA256SUMS"}, "internal checksum membership mismatch")
        for name, digest in inner.items():
            require(sha256(root / name) == digest, f"internal checksum mismatch: {name}")

        metadata = json.loads((root / "VERSION.json").read_bytes())
        target_os, target_arch = metadata["target"].split("/")
        label = runtime_label(metadata["target"], emulated)
        version = invoke(root, ("--version",), 0)
        require((version["os"], version["arch"], version["cgo_enabled"], version["version"], version["revision"])
                == (target_os, target_arch, "0", metadata["version"], metadata["revision"]),
                "offline binary identity disagrees with package metadata")
        print(f"{metadata['target']} {label} runtime")

        usage = (root / "USAGE.md").read_text(encoding="utf-8").splitlines()

        def quickstart(args, exit_code):
            command = shlex.join((BINARY, *args))
            require(command in usage, f"USAGE.md is missing quickstart command: {command}")
            return invoke(root, args, exit_code)

        verified = quickstart(("verify", EVIDENCE), 0)
        require(verified["format_version"] == 1 and verified["integrity"] == "checksums_verified_not_authenticity",
                "unexpected verification result")
        print(f"verify exit 0 {verified['integrity']}")
        for policy, verdict, exit_code in SCENARIOS:
            result = quickstart(("evaluate", EVIDENCE, "--policy", f"{EXAMPLES}/{policy}.json"), exit_code)
            require(result["schema_version"] == 1 and result["kind"] == "offline_reliability_evaluation"
                    and result["status"] == verdict, f"unexpected evaluation result for {policy}")
            print(f"{policy} exit {exit_code} {json.dumps({'status': result['status']})}")
        for name, digest in inner.items():
            require(sha256(root / name) == digest, f"packaged input changed: {name}")
        print(f"{len(inner)} internal checksums verified before and after the smoke test")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="candidate .tar.gz next to its outer SHA256SUMS")
    parser.add_argument("--emulated", action="store_true", help="label a run using already configured CPU emulation")
    args = parser.parse_args()
    try:
        run(args.archive, args.emulated)
    except (KeyError, OSError, ValueError, subprocess.TimeoutExpired, tarfile.TarError) as error:
        parser.exit(1, f"smoke test failed: {error}\n")


if __name__ == "__main__":
    main()
