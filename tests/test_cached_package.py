import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "build_cached_package", ROOT / "packaging" / "build_cached_package.py"
)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def make_stage(tmp_path: Path) -> Path:
    stage = tmp_path / "stage"
    for relative in module.REQUIRED:
        path = stage / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
    (stage / "_internal" / "datapilot-build-profile.json").write_text(
        json.dumps({"mode": "sqlite"}), encoding="utf-8"
    )
    return stage


def test_verify_stage_accepts_clean_sqlite_bundle(tmp_path):
    stage = make_stage(tmp_path)

    module.verify_stage(stage, "sqlite")


def test_verify_stage_rejects_missing_resources(tmp_path):
    stage = make_stage(tmp_path)
    (stage / "DataPilot.exe").unlink()

    try:
        module.verify_stage(stage, "sqlite")
    except SystemExit as exc:
        assert "DataPilot.exe" in str(exc)
    else:
        raise AssertionError("missing DataPilot.exe should fail verification")


def test_verify_stage_rejects_local_runtime_data(tmp_path):
    stage = make_stage(tmp_path)
    (stage / ".env").write_text("SECRET=value", encoding="utf-8")

    try:
        module.verify_stage(stage, "sqlite")
    except SystemExit as exc:
        assert ".env" in str(exc)
    else:
        raise AssertionError("local .env should fail verification")


def test_create_payload_returns_content_hash_and_contains_stage_files(tmp_path):
    stage = make_stage(tmp_path)
    payload = tmp_path / "payload.zip"

    key = module.create_payload(stage, payload)

    assert key == hashlib.sha256(payload.read_bytes()).hexdigest()
    with zipfile.ZipFile(payload) as archive:
        names = set(archive.namelist())
    assert "DataPilot.exe" in names
    assert "_internal/datapilot-build-profile.json" in names


def test_create_cache_key_changes_when_native_resources_change(tmp_path):
    stage = make_stage(tmp_path)
    payload = tmp_path / "payload.zip"
    module.create_payload(stage, payload)
    native = tmp_path / "native.bin"
    native.write_bytes(b"first")

    first = module.create_cache_key(payload, (native,))
    native.write_bytes(b"second")
    second = module.create_cache_key(payload, (native,))

    assert first != second
