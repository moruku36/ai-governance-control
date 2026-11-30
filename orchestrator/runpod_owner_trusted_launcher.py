"""Install-only RunPod credential-owner launcher.

This source file is a distribution payload, not an in-checkout owner command. An owner
must install a reviewed copy in an owner-controlled directory outside every repository
that workers or contributors can write. Run only that installed copy with ``-I -S``.

The launcher captures every approved repository source as bytes, verifies all captures,
and then serves only those bytes through a closed in-memory importer. Repository paths,
bytecode, preloaded modules, unknown package children, and changed files are never used as
executable input.
"""

import hashlib
import importlib
import importlib.abc
import importlib.util
import json
import os
import re
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType, SimpleNamespace

MAX_APPROVAL_BYTES = 8192
MAX_SOURCE_BYTES = 1024 * 1024
PACKAGE = "orchestrator"
APPROVAL_KEYS = {
    "owner_approved",
    "operation",
    "approval_id",
    "expires_utc",
    "owner_sid",
    "repo_root",
    "python_exe",
    "pins",
}
SHA256 = re.compile(r"[0-9a-f]{64}")


class TrustError(Exception):
    """Fail-closed launcher error whose details are never displayed."""


@dataclass(frozen=True)
class ModulePin:
    module: str
    pin: str
    relative_path: str
    package: bool = False


@dataclass(frozen=True)
class Manifest:
    action: str
    entry_arguments: tuple[str, ...]
    config: str
    operation: str
    entry_module: str
    modules: tuple[ModulePin, ...]


@dataclass(frozen=True)
class CapturedSource:
    module: str
    path: Path
    source: bytes
    package: bool


ENROLLMENT_MODULES = (
    ModulePin(PACKAGE, "package_init", "orchestrator/__init__.py", True),
    ModulePin(
        "orchestrator.runpod_local_owner_bootstrap",
        "bootstrap",
        "orchestrator/runpod_local_owner_bootstrap.py",
    ),
    ModulePin(
        "orchestrator.runpod_local_credential",
        "runpod_local_credential.py",
        "orchestrator/runpod_local_credential.py",
    ),
    ModulePin(
        "orchestrator.windows_credential_store",
        "windows_credential_store.py",
        "orchestrator/windows_credential_store.py",
    ),
)
ACCOUNT_MODULES = (
    ModulePin(PACKAGE, "package_init", "orchestrator/__init__.py", True),
    ModulePin(
        "orchestrator.runpod_v2_account_owner_entry",
        "entry",
        "orchestrator/runpod_v2_account_owner_entry.py",
    ),
    ModulePin(
        "orchestrator.runpod_v2_account_adapter",
        "adapter",
        "orchestrator/runpod_v2_account_adapter.py",
    ),
    ModulePin(
        "orchestrator.runpod_local_credential",
        "credential",
        "orchestrator/runpod_local_credential.py",
    ),
    ModulePin(
        "orchestrator.windows_credential_store",
        "store",
        "orchestrator/windows_credential_store.py",
    ),
)


def _manifest(action, arguments, config, operation, entry, modules):
    return Manifest(action, arguments, config, operation, entry, modules)


ACTIONS = {
    "--preflight": _manifest(
        "--preflight",
        ("--preflight",),
        "runpod-local-enrollment-approval.local.json",
        "enroll+initial-local-read",
        "orchestrator.runpod_local_owner_bootstrap",
        ENROLLMENT_MODULES,
    ),
    "--owner-enroll": _manifest(
        "--owner-enroll",
        ("--owner-enroll",),
        "runpod-local-enrollment-approval.local.json",
        "enroll+initial-local-read",
        "orchestrator.runpod_local_owner_bootstrap",
        ENROLLMENT_MODULES,
    ),
    "--account-read": _manifest(
        "--account-read",
        ("--run",),
        "runpod-v2-account-read-approval.local.json",
        "runpod.account.read.once",
        "orchestrator.runpod_v2_account_owner_entry",
        ACCOUNT_MODULES,
    ),
}


def _unique(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise TrustError("duplicate approval key")
        value[key] = item
    return value


def _reject_number(_value):
    raise TrustError("unsupported approval number")


def _canonical_no_links(path, *, directory=False):
    candidate = Path(os.path.abspath(os.fspath(path)))
    try:
        resolved = candidate.resolve(strict=True)
        named = os.lstat(candidate)
    except (OSError, RuntimeError):
        raise TrustError("missing trusted path") from None
    if os.path.normcase(str(candidate)) != os.path.normcase(str(resolved)):
        raise TrustError("linked paths are forbidden")
    expected = stat.S_ISDIR(named.st_mode) if directory else stat.S_ISREG(named.st_mode)
    if not expected:
        raise TrustError("unexpected trusted path type")
    return resolved


def _open_regular(path):
    canonical = _canonical_no_links(path)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_CLOEXEC", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(canonical, flags)
    except OSError:
        raise TrustError("trusted file open failed") from None
    try:
        opened = os.fstat(descriptor)
        named = os.stat(canonical, follow_symlinks=False)
        if not stat.S_ISREG(opened.st_mode) or not os.path.samestat(opened, named):
            raise TrustError("trusted file changed before open")
        return descriptor, opened
    except Exception:
        os.close(descriptor)
        raise


def _stable(stat_result):
    return (
        stat_result.st_dev,
        stat_result.st_ino,
        stat_result.st_size,
        stat_result.st_mtime_ns,
    )


def _read_regular(path, *, limit):
    descriptor, before = _open_regular(path)
    try:
        with os.fdopen(descriptor, "rb", closefd=True) as handle:
            value = handle.read(limit + 1)
            after = os.fstat(handle.fileno())
    except OSError:
        raise TrustError("trusted file read failed") from None
    if len(value) > limit or _stable(before) != _stable(after):
        raise TrustError("trusted file was oversized or changed")
    return value


def _hash_regular(path):
    descriptor, before = _open_regular(path)
    digest = hashlib.sha256()
    try:
        with os.fdopen(descriptor, "rb", closefd=True) as handle:
            while True:
                block = handle.read(1024 * 1024)
                if not block:
                    break
                digest.update(block)
            after = os.fstat(handle.fileno())
    except OSError:
        raise TrustError("trusted file hash failed") from None
    if _stable(before) != _stable(after):
        raise TrustError("trusted file changed while hashing")
    return digest.hexdigest()


def _same(left, right):
    return os.path.normcase(str(left)) == os.path.normcase(str(right))


def _inside(path, root):
    try:
        common = os.path.commonpath((str(path), str(root)))
    except ValueError:
        return False
    return os.path.normcase(common) == os.path.normcase(str(root))


def _approval(root, manifest):
    path = root.parent / manifest.config
    raw = _read_regular(path, limit=MAX_APPROVAL_BYTES)
    try:
        data = json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_constant=_reject_number,
            parse_float=_reject_number,
        )
    except (UnicodeError, ValueError, TypeError, TrustError):
        raise TrustError("invalid approval") from None
    if type(data) is not dict or set(data) != APPROVAL_KEYS:
        raise TrustError("invalid approval shape")
    if data["owner_approved"] is not True or data["operation"] != manifest.operation:
        raise TrustError("wrong approval operation")
    if type(data["repo_root"]) is not str or type(data["python_exe"]) is not str:
        raise TrustError("invalid approved paths")
    approved_root = _canonical_no_links(data["repo_root"], directory=True)
    approved_python = _canonical_no_links(data["python_exe"])
    running_python = _canonical_no_links(sys.executable)
    if not _same(approved_root, root) or not _same(approved_python, running_python):
        raise TrustError("approval path mismatch")
    pins = data["pins"]
    expected_pins = {item.pin for item in manifest.modules} | {"python.exe"}
    if (
        type(pins) is not dict
        or set(pins) != expected_pins
        or not all(type(value) is str and SHA256.fullmatch(value) for value in pins.values())
    ):
        raise TrustError("invalid approval pins")
    return data, raw, running_python


def _capture_sources(root, manifest, pins):
    captured = {}
    for item in manifest.modules:
        path = root / item.relative_path
        source = _read_regular(path, limit=MAX_SOURCE_BYTES)
        if hashlib.sha256(source).hexdigest() != pins[item.pin]:
            raise TrustError("source pin mismatch")
        captured[item.module] = CapturedSource(item.module, path, source, item.package)
    return captured


class CapturedSourceFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """Closed importer for the verified source snapshot; never reads a module path."""

    def __init__(self, captured):
        self._captured = captured

    def find_spec(self, fullname, path=None, target=None):
        if fullname != PACKAGE and not fullname.startswith(PACKAGE + "."):
            return None
        item = self._captured.get(fullname)
        if item is None:
            raise ImportError("unapproved orchestrator module")
        spec = importlib.util.spec_from_loader(fullname, self, is_package=item.package)
        if spec is None:
            raise ImportError("approved module has no specification")
        spec.origin = str(item.path)
        spec.has_location = True
        if item.package:
            spec.submodule_search_locations = [str(item.path.parent)]
        return spec

    def create_module(self, spec):
        return None

    def exec_module(self, module: ModuleType):
        item = self._captured.get(module.__name__)
        if item is None:
            raise ImportError("unapproved orchestrator module")
        module.__file__ = str(item.path)
        module.__cached__ = None
        code = compile(item.source, str(item.path), "exec", dont_inherit=True)
        # Execute the SHA-256-verified bytes captured by _capture_sources.
        exec(code, module.__dict__)  # noqa: S102


def _runtime(manifest):
    credential = importlib.import_module("orchestrator.runpod_local_credential")
    if manifest.action in {"--preflight", "--owner-enroll"}:
        return SimpleNamespace(
            sid=credential.current_windows_sid,
            scope=credential.LocalScope,
            enroll=credential.run_owner_enrollment,
        )
    adapter = importlib.import_module("orchestrator.runpod_v2_account_adapter")
    return SimpleNamespace(
        sid=credential.current_windows_sid,
        scope=credential.LocalScope,
        execute=adapter.read_account_once,
    )


def _forbid_runtime(_root):
    raise TrustError("preflight cannot load the credential runtime")


def _fixed_runtime(runtime):
    def load(_root):
        return runtime

    return load


def _execute(manifest, root, captured):
    if any(name == PACKAGE or name.startswith(PACKAGE + ".") for name in sys.modules):
        raise TrustError("preloaded repository module")
    finder = CapturedSourceFinder(captured)
    old_dont_write_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    sys.meta_path.insert(0, finder)
    try:
        entry = importlib.import_module(manifest.entry_module)
        if manifest.action == "--preflight":
            runtime_loader = _forbid_runtime
        else:
            runtime_loader = _fixed_runtime(_runtime(manifest))
        unexpected = {
            name
            for name in sys.modules
            if (name == PACKAGE or name.startswith(PACKAGE + ".")) and name not in captured
        }
        if unexpected:
            raise TrustError("unapproved repository module loaded")
        return entry.main(
            list(manifest.entry_arguments),
            root=root,
            python=sys.executable,
            loader=runtime_loader,
        )
    finally:
        if finder in sys.meta_path:
            sys.meta_path.remove(finder)
        for name in tuple(sys.modules):
            if name == PACKAGE or name.startswith(PACKAGE + "."):
                sys.modules.pop(name, None)
        sys.dont_write_bytecode = old_dont_write_bytecode


def _launch(action, repo_root):
    if not sys.flags.isolated or not sys.flags.no_site:
        raise TrustError("isolated no-site Python required")
    manifest = ACTIONS.get(action)
    if manifest is None:
        raise TrustError("unknown owner operation")
    if not Path(repo_root).is_absolute():
        raise TrustError("absolute repository path required")
    root = _canonical_no_links(repo_root, directory=True)
    launcher = _canonical_no_links(__file__)
    if _inside(launcher, root):
        raise TrustError("launcher must be installed outside the repository")
    for item in sys.path:
        try:
            candidate = Path(item or os.getcwd()).resolve(strict=False)
        except (OSError, RuntimeError):
            continue
        if _inside(candidate, root):
            raise TrustError("repository path is importable")
    approval, approval_bytes, running_python = _approval(root, manifest)
    captured = _capture_sources(root, manifest, approval["pins"])
    if _hash_regular(running_python) != approval["pins"]["python.exe"]:
        raise TrustError("interpreter pin mismatch")
    if _read_regular(root.parent / manifest.config, limit=MAX_APPROVAL_BYTES) != approval_bytes:
        raise TrustError("approval changed during capture")
    return _execute(manifest, root, captured)


def main(argv=None):
    arguments = sys.argv[1:] if argv is None else list(argv)
    try:
        if len(arguments) != 3 or arguments[0] != "--repo":
            raise TrustError("expected --repo, absolute path, and one operation")
        return _launch(arguments[2], arguments[1])
    except (Exception, KeyboardInterrupt):  # noqa: BLE001 - status only; paths stay private
        print("status: denied")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
