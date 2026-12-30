"""What the machine is, recorded with every run. No host name, user or path."""

from __future__ import annotations

import os
import platform
import re
import stat
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from .subjects import InvalidInput


def check_cpus(cpus: list[int] | None) -> None:
    """Linux may silently intersect a request with the process's cpuset."""
    if cpus is None:
        return
    if not hasattr(os, "sched_setaffinity") or not hasattr(os, "sched_getaffinity"):
        raise InvalidInput("--cpus needs CPU affinity, which this platform lacks")
    if missing := set(cpus) - os.sched_getaffinity(0):
        raise InvalidInput(f"--cpus includes CPUs outside the allowed set: {sorted(missing)}")


def _sysctl(*arguments: str) -> str | None:
    done = subprocess.run(["sysctl", *arguments], capture_output=True, text=True, errors="replace", check=False)
    return done.stdout.strip() if done.returncode == 0 else None


def _darwin_flags() -> list[str] | None:
    """The feature flags macOS states: one list on Intel, a key for each feature on Apple Silicon."""
    if intel := _sysctl("-n", "machdep.cpu.features"):
        return sorted(intel.split())
    keys = (line.partition(":") for line in (_sysctl("hw.optional") or "").splitlines())
    return sorted(key.removeprefix("hw.optional.") for key, _, value in keys if value.strip() == "1") or None


def _cpu() -> tuple[str | None, list[str] | None]:
    """The CPU's model and its feature flags."""
    if sys.platform == "darwin":
        return _sysctl("-n", "machdep.cpu.brand_string") or None, _darwin_flags()
    model = flags = None
    part: dict[str, str] = {}
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        key, _, value = line.partition(":")
        if key.strip() == "model name":
            model = model or value.strip()
        elif key.strip() in ("flags", "Features"):  # x86 and arm64
            flags = flags or sorted(value.split())
        elif key.strip() in ("CPU implementer", "CPU part"):
            part.setdefault(key.strip(), value.strip())
    # arm64 kernels name no model, only its numbers.
    return model or " ".join(f"{k} {v}" for k, v in part.items()) or None, flags


def _operating_system() -> str:
    if sys.platform == "darwin":
        return f"macOS {platform.mac_ver()[0]}"
    try:
        return platform.freedesktop_os_release()["PRETTY_NAME"]
    except OSError:
        return platform.system()


def _first_line(path: str) -> str | None:
    try:
        return Path(path).read_text().split("\n")[0]
    except OSError:
        return None


def _mounted_type(mount: bytes, mountinfo: bytes) -> str | None:
    """The filesystem type in the one record of a mount ID, or None unless that record is whole.

    The kernel ends a record with a newline and separates its fields with one
    space. It escapes those two in a name, but no other character that Python
    takes for the end of a line or for white space.
    """
    records = [line for line in mountinfo.split(b"\n") if line.split(b" ")[0] == mount]
    # ID, parent, device, root, mount point, options, any number of optional fields, "-", type, source, options.
    whole = rb"\d+ \d+ \d+:\d+ [^ ]+ /[^ ]* [^ ]+(?: [^ ]+)*? - ([\w.-]+) .+"
    entry = re.fullmatch(whole, records[0]) if len(records) == 1 else None
    return entry[1].decode() if entry else None


def _linux_filesystem(path: Path) -> str | None:
    """The type of the mount that holds a path. The kernel names the mount, so one that hides another is no matter."""
    handle = os.open(path, os.O_PATH)
    try:
        opened = Path(f"/proc/self/fdinfo/{handle}").read_bytes()
        mount = re.search(rb"^mnt_id:\s*(\d+)$", opened, re.MULTILINE)
        return _mounted_type(mount[1], Path("/proc/self/mountinfo").read_bytes()) if mount else None
    finally:
        os.close(handle)


def _darwin_filesystem(path: Path, mounts: str) -> str | None:
    """The type of the volume that holds a path, by device: firmlinks hide the volume from the path itself."""
    device = path.stat().st_dev
    for line in mounts.splitlines():
        if entry := re.fullmatch(r".+? on (/.*) \((\w+)(?:, [^()]*)?\)", line):
            try:
                if os.stat(entry[1]).st_dev == device:
                    return entry[2]
            except OSError:
                continue  # A mount this user may not look at.
    return None


def _storage_at(path: Path) -> dict[str, Any]:
    filesystem = block_bytes = None
    try:
        path = path.resolve(strict=True)
        block_bytes = os.statvfs(path).f_bsize or None
        if sys.platform == "darwin":
            done = subprocess.run(["/sbin/mount"], capture_output=True, text=True, errors="replace", check=False)
            filesystem = _darwin_filesystem(path, done.stdout)
        else:
            filesystem = _linux_filesystem(path)
    except OSError:
        pass  # Not known, which a comparison says.
    return {"filesystem": filesystem, "block_bytes": block_bytes}


def storage(paths: Iterable[Path]) -> dict[str, Any]:
    """What of the storage of some files can change a peak RSS, and nothing that names it.

    A value is None if it is not known for one of them, or not the same for all.
    No path, mount point, device, volume name or size: they would identify the
    machine, and equal ones would not show that two stores behave alike.
    """
    found = [_storage_at(path) for path in paths]
    values = {name: {each[name] for each in found} for name in ("filesystem", "block_bytes")}
    return {name: value.pop() if len(value) == 1 else None for name, value in values.items()}


def installed(environment: Path) -> list[Path]:
    """A path on each device that holds some of what is installed in an environment.

    Any part can be elsewhere: a store may link to its environments, and uv can
    link to the files in its cache. So this looks at whatever a path under the
    environment's ``lib`` leads to, through links to directories too, and raises
    an ``OSError`` if it cannot look at some of it. A path is followed once, by
    its name without links, so links that lead back end. An inode number would
    not do: a directory mounted twice has one, and can have different mounts in it.
    This reads no file, so it caches no library.
    """
    places: dict[int, Path] = {}
    root = (environment / "lib").resolve(strict=True)
    seen, waiting = {root}, [root]
    while waiting:
        path = waiting.pop()
        status = path.stat()
        places.setdefault(status.st_dev, path)
        if not stat.S_ISDIR(status.st_mode):
            continue
        with os.scandir(path) as entries:
            for entry in entries:
                target = path / entry.name
                if entry.is_symlink():
                    target = target.resolve(strict=True)
                if target not in seen:
                    seen.add(target)
                    waiting.append(target)
    return list(places.values())


def storage_of_environments(environments: Iterable[Path]) -> dict[str, Any]:
    """The storage of the libraries that measured processes map, if it is one for all of them."""
    try:
        return storage([path for environment in environments for path in installed(environment)])
    except OSError:
        return storage([])  # Some of it cannot be looked at.


def describe(cpus: list[int] | None) -> dict[str, Any]:
    """The host, and the CPUs measured processes may use (which sizes every thread pool).

    What the platform does not have is said in words. ``None`` is only for what
    could not be found out, and never counts as equal to another run's.
    """
    model, flags = _cpu()
    affinity = getattr(os, "sched_getaffinity", None)
    # Without affinity a process may use them all.
    allowed = cpus or (sorted(affinity(0)) if affinity else list(range(os.cpu_count() or 0)) or None)
    return {
        "cpu_model": model,
        "cpu_flags": flags,
        "machine": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "usable_cpus": allowed,
        "cpu_governor": _first_line("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor") or "none exposed",
        "memory_bytes": os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES"),
        "os": _operating_system(),
        "kernel": f"{platform.system()} {platform.release()}",
    }
