"""Static contracts for the install-only captured-source owner launcher."""

import importlib.util

import pytest

from orchestrator import runpod_local_owner_bootstrap as enrollment
from orchestrator import runpod_owner_trusted_launcher as launcher
from orchestrator import runpod_v2_account_owner_entry as account


def test_manifests_cover_every_entrypoint_pin():
    enrollment_pins = {item.pin: item.relative_path for item in launcher.ENROLLMENT_MODULES}
    account_pins = {item.pin: item.relative_path for item in launcher.ACCOUNT_MODULES}

    assert enrollment_pins == enrollment.PIN_FILES
    assert account_pins == account.PINS
    assert launcher.ACTIONS["--owner-enroll"].entry_module == enrollment.__name__
    assert launcher.ACTIONS["--account-read"].entry_module == account.__name__


def test_preflight_manifest_captures_but_does_not_request_runtime():
    manifest = launcher.ACTIONS["--preflight"]

    assert manifest.modules == launcher.ENROLLMENT_MODULES
    assert manifest.entry_arguments == ("--preflight",)


def test_closed_finder_refuses_unapproved_package_children():
    finder = launcher.CapturedSourceFinder({})

    with pytest.raises(ImportError, match="unapproved orchestrator module"):
        finder.find_spec("orchestrator.unapproved")
    assert finder.find_spec("json") is None


def test_captured_loader_ignores_mutated_source_path(tmp_path):
    path = tmp_path / "synthetic.py"
    path.write_text("VALUE = 'path'\n", encoding="utf-8")
    name = "orchestrator.synthetic"
    captured = launcher.CapturedSource(name, path, b"VALUE = 'captured'\n", False)
    finder = launcher.CapturedSourceFinder({name: captured})
    spec = finder.find_spec(name)
    module = importlib.util.module_from_spec(spec)

    finder.exec_module(module)

    assert module.VALUE == "captured"
    assert module.__cached__ is None


def test_source_capture_rejects_bytes_outside_approval(tmp_path):
    root = tmp_path / "repo"
    path = root / "orchestrator" / "synthetic.py"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"unapproved source\n")
    pin = launcher.ModulePin(
        "orchestrator.synthetic", "synthetic", "orchestrator/synthetic.py"
    )
    manifest = launcher.Manifest("--synthetic", (), "approval.json", "operation", pin.module, (pin,))

    with pytest.raises(launcher.TrustError, match="source pin mismatch"):
        launcher._capture_sources(root, manifest, {"synthetic": "0" * 64})


def test_execute_rejects_preloaded_orchestrator_modules():
    manifest = launcher.ACTIONS["--preflight"]

    with pytest.raises(launcher.TrustError, match="preloaded repository module"):
        launcher._execute(manifest, None, {})
