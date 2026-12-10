#!/usr/bin/env python3
"""Build the single-file DataPilot cache launcher from a PyInstaller onedir tree."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


REQUIRED = (
    "DataPilot.exe",
    "_internal/datapilot-build-profile.json",
    "_internal/db_auto_router/webui/static/index.html",
    "_internal/tools/mcp-app-icon.ico",
    "_internal/mysql-client/mysqldump.exe",
    "_internal/mysql-client/LICENSE",
    "_internal/pg-client/pg_dump.exe",
    "_internal/pg-client/LICENSE",
)


def verify_stage(stage: Path, mode: str) -> None:
    missing = [name for name in REQUIRED if not (stage / name).is_file()]
    if missing:
        raise SystemExit("Missing staged resources: " + ", ".join(missing))

    forbidden = []
    for path in stage.rglob("*"):
        relative = path.relative_to(stage)
        parts = {part.lower() for part in relative.parts}
        if path.name.lower() in {".env", "datasources.db"} or "data" in parts or "logs" in parts:
            forbidden.append(relative.as_posix())
    if forbidden:
        raise SystemExit("Forbidden staged entries: " + ", ".join(forbidden[:20]))

    profile_path = stage / "_internal" / "datapilot-build-profile.json"
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if profile.get("mode") != mode:
        raise SystemExit(f"Embedded mode mismatch: expected {mode}, got {profile.get('mode')}")


def create_payload(stage: Path, payload: Path) -> str:
    payload.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(payload, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(stage.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(stage).as_posix())
    digest = hashlib.sha256()
    with payload.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_csc() -> Path:
    windows = Path(os.environ.get("WINDIR", r"C:\Windows"))
    candidates = (
        windows / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe",
        windows / "Microsoft.NET" / "Framework" / "v4.0.30319" / "csc.exe",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise SystemExit("C# compiler not found. Install .NET Framework 4.x on Windows.")


def find_webview2_sdk() -> tuple[Path, Path, Path]:
    import webview

    lib = Path(webview.__file__).resolve().parent / "lib"
    core = lib / "Microsoft.Web.WebView2.Core.dll"
    winforms = lib / "Microsoft.Web.WebView2.WinForms.dll"
    loader = lib / "runtimes" / "win-x64" / "native" / "WebView2Loader.dll"
    missing = [str(path) for path in (core, winforms, loader) if not path.is_file()]
    if missing:
        raise SystemExit("Missing WebView2 SDK files: " + ", ".join(missing))
    return core, winforms, loader


def create_cache_key(payload: Path, native_files: tuple[Path, ...]) -> str:
    digest = hashlib.sha256()
    for path in (payload,) + native_files:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    return digest.hexdigest()


def compile_native_host(csc: Path, source: Path, core: Path, winforms: Path,
                        output: Path) -> None:
    framework = csc.parent
    references = (
        framework / "System.dll",
        framework / "System.Core.dll",
        framework / "System.Drawing.dll",
        framework / "System.Windows.Forms.dll",
        core,
        winforms,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        str(csc),
        "/nologo",
        "/target:library",
        "/platform:x64",
        "/optimize+",
        "/langversion:5",
        f"/out:{output}",
        str(source),
    ]
    command.extend(f"/reference:{path}" for path in references)
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise SystemExit(f"Native WebView2 host compilation failed with exit code {completed.returncode}")
    if not output.is_file():
        raise SystemExit(f"Compiler did not create {output}")


def compile_launcher(csc: Path, source: Path, payload: Path, key_file: Path,
                     output: Path, icon: Path, native_host: Path, core: Path,
                     winforms: Path, loader: Path) -> None:
    framework = csc.parent
    references = (
        framework / "System.dll",
        framework / "System.Core.dll",
        framework / "System.Drawing.dll",
        framework / "System.Windows.Forms.dll",
        framework / "System.IO.Compression.dll",
    )
    missing = [str(path) for path in references if not path.is_file()]
    if missing:
        raise SystemExit("Missing .NET reference assemblies: " + ", ".join(missing))

    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        str(csc),
        "/nologo",
        "/target:winexe",
        "/platform:x64",
        "/optimize+",
        "/langversion:5",
        f"/win32icon:{icon}",
        f"/reference:{references[0]}",
        f"/reference:{references[1]}",
        f"/reference:{references[2]}",
        f"/reference:{references[3]}",
        f"/reference:{references[4]}",
        f"/resource:{payload},DataPilotCache.payload.zip",
        f"/resource:{key_file},DataPilotCache.key.txt",
        f"/resource:{native_host},DataPilotCache.native_host.dll",
        f"/resource:{core},DataPilotCache.webview2.core.dll",
        f"/resource:{winforms},DataPilotCache.webview2.winforms.dll",
        f"/resource:{loader},DataPilotCache.webview2.loader.dll",
        f"/out:{output}",
        str(source),
    ]
    completed = subprocess.run(command, check=False)
    if completed.returncode != 0:
        raise SystemExit(f"C# compiler failed with exit code {completed.returncode}")
    if not output.is_file():
        raise SystemExit(f"Compiler did not create {output}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--icon", required=True, type=Path)
    parser.add_argument("--mode", required=True, choices=("sqlite", "mysql"))
    parser.add_argument("--source", type=Path, default=Path(__file__).with_name("cache_launcher.cs"))
    parser.add_argument(
        "--native-source",
        type=Path,
        default=Path(__file__).with_name("native_webview_host.cs"),
    )
    args = parser.parse_args()

    stage = args.stage.resolve()
    output = args.output.resolve()
    icon = args.icon.resolve()
    source = args.source.resolve()
    native_source = args.native_source.resolve()
    verify_stage(stage, args.mode)

    csc = find_csc()
    core, winforms, loader = find_webview2_sdk()
    with tempfile.TemporaryDirectory(prefix="datapilot-cached-build-") as temp:
        temp_dir = Path(temp)
        payload = temp_dir / "payload.zip"
        key_file = temp_dir / "key.txt"
        native_host = temp_dir / "NativeWebViewHost.dll"
        create_payload(stage, payload)
        compile_native_host(csc, native_source, core, winforms, native_host)
        key = create_cache_key(payload, (native_host, core, winforms, loader))
        payload_bytes = payload.stat().st_size
        key_file.write_text(key, encoding="ascii")
        compile_launcher(
            csc,
            source,
            payload,
            key_file,
            output,
            icon,
            native_host,
            core,
            winforms,
            loader,
        )

    print(json.dumps({
        "output": str(output),
        "cache_key": key,
        "payload_bytes": payload_bytes,
        "launcher_bytes": output.stat().st_size,
        "mode": args.mode,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
