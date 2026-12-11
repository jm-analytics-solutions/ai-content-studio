#!/usr/bin/env python3
"""Agent/provider-independent CLI for AI Content Studio (stdlib only)."""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from acs_media import benchmark, demo, executable, physical_hardware
from acs_preferences import DEFAULTS, agent_command, configure, preferences

DEFAULT_ROOT = Path(__file__).resolve().parents[1]
PROFILES_FILE = Path(__file__).resolve().parents[1] / "profiles" / "performance.json"


def root_path(value: str | None) -> Path:
    raw = value or os.environ.get("AI_CONTENT_STUDIO_ROOT") or os.environ.get("AV_FRAMEWORK_ROOT")
    return Path(raw).expanduser().resolve() if raw else DEFAULT_ROOT.resolve()


def read_json(path: Path, default: dict[str, Any] | None = None) -> dict[str, Any]:
    if not path.is_file():
        return default or {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else (default or {})
    except (OSError, json.JSONDecodeError):
        return default or {}


def config_for(root: Path) -> dict[str, Any]:
    result = read_json(root / "config.json")
    for path in (root / "config.local.json", root / ".local" / "config.json"):
        local = read_json(path)
        for key, value in local.items():
            if key == "paths" and isinstance(value, dict):
                result.setdefault("paths", {}).update(value)
            elif key == "providers" and isinstance(value, dict):
                result.setdefault("providers", {}).update(value)
            else:
                result[key] = value
    return result


def memory_bytes() -> int | None:
    if os.name == "nt":
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        state = MEMORYSTATUSEX()
        state.dwLength = ctypes.sizeof(state)
        try:
            return int(state.ullTotalPhys) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)) else None
        except (AttributeError, OSError):
            return None
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemTotal:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def version(command: list[str]) -> str | None:
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=5, check=False)
        if result.returncode == 0:
            return (result.stdout or result.stderr).strip().splitlines()[0][:180]
    except (OSError, subprocess.SubprocessError, IndexError):
        pass
    return None


def locate_configured(root: Path, name: str, configured: str, env_name: str | None = None) -> str | None:
    value = os.environ.get(env_name, "") if env_name else ""
    value = value or configured
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = root / path
    return str(path.resolve()) if path.exists() else None


def doctor(root: Path, as_json: bool) -> int:
    config = config_for(root)
    paths = config.get("paths", {}) if isinstance(config.get("paths"), dict) else {}
    ffmpeg = executable(root, paths, 'ffmpeg')
    ffprobe = executable(root, paths, 'ffprobe')
    node = shutil.which("node")
    git = shutil.which("git")
    gh = shutil.which("gh")
    memory = memory_bytes()
    disk_free = shutil.disk_usage(root if root.exists() else root.parent).free
    gpu = version(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
    python_candidates = [
        locate_configured(root, "python", str(paths.get("python", "")), "HYPERFRAMES_PYTHON"),
        str(root / "tools" / ".venv" / "Scripts" / "python.exe") if (root / "tools" / ".venv" / "Scripts" / "python.exe").is_file() else None,
        str(root / "tools" / ".venv" / "bin" / "python") if (root / "tools" / ".venv" / "bin" / "python").is_file() else None,
        sys.executable,
    ]
    python_path = next((p for p in python_candidates if p), sys.executable)
    whisper = locate_configured(root, "whisper_cli", str(paths.get("whisper_cli", "")), "HYPERFRAMES_WHISPER_PATH")
    hf_value = os.environ.get("HYPERFRAMES_CLI_ENTRY", str(paths.get("hyperframes_cli", "")))
    hyperframes = locate_configured(root, "hyperframes_cli", hf_value)
    if not hyperframes:
        for candidate in (root / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs", root / ".runtime" / "hyperframes" / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"):
            if candidate.is_file():
                hyperframes = str(candidate.resolve())
                break
    pybin = Path(python_path)
    deps = {}
    if pybin.exists():
        probe = "import importlib.util,json; print(json.dumps({x:bool(importlib.util.find_spec(m)) for x,m in {'Pillow':'PIL','numpy':'numpy','opencv':'cv2','soundfile':'soundfile','kokoro':'kokoro_onnx','onnxruntime':'onnxruntime'}.items()}))"
        output = version([str(pybin), "-c", probe])
        if output:
            try:
                deps = json.loads(output)
            except json.JSONDecodeError:
                deps = {}
    cores, installed_ram, drive = physical_hardware()
    ram_gib = round((installed_ram or memory) / (1024 ** 3), 1) if installed_ram or memory else None
    disk_gib = round(disk_free / (1024 ** 3), 1)
    threads = os.cpu_count()
    minimum = {"ram": None if ram_gib is None else ram_gib >= 16,
               "cpu": None if cores is None or threads is None else cores >= 4 and threads >= 8,
               "disk": disk_gib >= 30, "ssd": None if drive == "unknown" else drive.upper() == "SSD"}
    recommended_profile = ("low_resource" if False in minimum.values() else
                           "advanced" if (ram_gib or 0) >= 64 and (cores or 0) >= 8 and disk_gib >= 100 else "balanced")
    checks = {
        "python": {"available": bool(python_path), "version": version([python_path, "--version"]), "executable": "selected (path withheld)"},
        "ffmpeg": {"available": bool(ffmpeg), "version": version([ffmpeg, "-version"]) if ffmpeg else None},
        "ffprobe": {"available": bool(ffprobe), "version": version([ffprobe, "-version"]) if ffprobe else None},
        "node": {"available": bool(node), "version": version([node, "--version"]) if node else None},
        "hyperframes": {"available": bool(hyperframes), "version": None},
        "whisper_cpp": {"available": bool(whisper)},
        "git": {"available": bool(git), "version": version([git, "--version"]) if git else None},
        "github_cli": {"available": bool(gh), "version": version([gh, "--version"]) if gh else None, "authentication_checked": False},
        "python_optional_dependencies": deps,
        "hardware": {"logical_cpus": threads, "physical_cores": cores, "ram_total_gib": ram_gib,
                      "disk_free_gib": disk_gib, "drive_media_type": drive, "nvidia_gpu": gpu,
                      "meets_proposed_minimum": minimum, "recommended_profile": recommended_profile},
        "configuration": {"portable_config_present": (root / "config.json").is_file(),
                          "local_config_present": any((root / p).is_file() for p in ("config.local.json", ".local/config.json")),
                          "root_is_git_repository": (root / ".git").exists()},
    }
    report = {"product": "AI Content Studio", "root": str(root), "status": "ready" if (root / "tools" / "acs.py").is_file() else "incomplete",
              "checks": checks}
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"AI Content Studio — {report['status']}\nRoot: {root}")
        for name, result in checks.items():
            if name in ("hardware", "configuration", "python_optional_dependencies"):
                continue
            print(f"  {'OK' if result.get('available') else 'OPTIONAL/MISSING'}  {name}: {result.get('version') or ''}")
        print("  Hardware:", json.dumps(checks["hardware"], ensure_ascii=False))
        print("  Optional Python modules:", json.dumps(deps, ensure_ascii=False))
        print("  Local overrides exist:", checks["configuration"]["local_config_present"])
    return 0 if report["status"] == "ready" else 2


def load_profiles() -> dict[str, Any]:
    return read_json(PROFILES_FILE)


def profile_command(root: Path, action: str, name: str | None, as_json: bool) -> int:
    profiles = load_profiles()
    if action == "list":
        result = {key: value.get("description", "") for key, value in profiles.items()}
        print(json.dumps(result, ensure_ascii=False, indent=2) if as_json else "\n".join(f"{key}: {value}" for key, value in result.items()))
        return 0
    if action == "show":
        config = config_for(root)
        active = config.get("performance_profile", "balanced")
        value = {"active": active, "settings": profiles.get(active, profiles.get("balanced"))}
        print(json.dumps(value, ensure_ascii=False, indent=2) if as_json else f"Perfil activo: {active}\n{json.dumps(value['settings'], ensure_ascii=False, indent=2)}")
        return 0
    if name not in profiles:
        print(f"Perfil desconocido: {name}. Opciones: {', '.join(profiles)}", file=sys.stderr)
        return 2
    local_path = root / ".local" / "config.json"
    local = read_json(local_path)
    local["performance_profile"] = name
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_text(json.dumps(local, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Perfil local fijado: {name} (guardado en configuración ignorada por Git)")
    return 0


def providers(root: Path, as_json: bool) -> int:
    cfg = config_for(root).get("providers", {})
    values = {
        "notion": {"optional": True, "enabled": bool(cfg.get("notion", {}).get("enabled", False)), "policy": "read-only by default"},
        "vidiq": {"optional": True, "enabled": bool(cfg.get("vidiq", {}).get("enabled", False)), "policy": "per-operation approval; writing/publishing/account changes denied"},
        "google_drive": {"optional": True, "enabled": False, "policy": "no built-in connector; use a separately authorized local copy"},
    }
    print(json.dumps(values, ensure_ascii=False, indent=2) if as_json else "\n".join(f"{key}: optional; {'enabled' if val['enabled'] else 'disabled'}; {val['policy']}" for key, val in values.items()))
    return 0


def main() -> int:
    # Keep the existing CLI and route the studio namespace to the shared workflow API.
    if len(sys.argv) > 1 and sys.argv[1] == 'studio':
        from studio_cli import main as studio
        return studio(sys.argv[2:])
    parser = argparse.ArgumentParser(prog="acs", description="Common, agent-independent AI Content Studio CLI")
    parser.add_argument("--root", help="Framework root (defaults to this CLI's parent directory)")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("doctor", help="Inspect hardware and available tools")
    sub.add_parser("profiles", help="List performance profiles")
    prof = sub.add_parser("profile", help="Show or set a local performance profile")
    prof.add_argument("action", choices=("show", "set"))
    prof.add_argument("name", nargs="?")
    sub.add_parser("providers", help="Show optional provider enablement without secrets")
    bench = sub.add_parser("benchmark", help="Run brief local encoder probes")
    bench.add_argument("--gpu", action="store_true", help="Test hardware encoders; fall back to CPU")
    bench.add_argument("--require-cpu", action="store_true")
    bench.add_argument("--apply", action="store_true", help="Save a CPU profile recommendation on first setup")
    cfg = sub.add_parser("configure", help="Set local choices (no credentials)")
    cfg.add_argument("--non-interactive", action="store_true")
    for key in DEFAULTS:
        cfg.add_argument('--' + key.replace('_', '-'))
    start = sub.add_parser("start", help="Start selected agent or show terminal commands")
    start.add_argument('--dry-run', action='store_true')
    sub.add_parser('preferences', help='Show local preferences as JSON')
    av = sub.add_parser('av', add_help=False, help='Run the local audiovisual tools')
    av.add_argument('args', nargs=argparse.REMAINDER)
    sample = sub.add_parser("demo", help="Render and validate a synthetic MP4 without an agent")
    sample.add_argument("--output", required=True)
    studio_cmd = sub.add_parser('studio', help='Campaigns, selective memory and procedural drafts')
    studio_cmd.add_argument('args', nargs=argparse.REMAINDER)
    args, remainder = parser.parse_known_args()
    if args.command == 'studio':
        from studio_cli import main as studio
        return studio(remainder + args.args)
    if remainder and args.command != 'av':
        parser.error('unrecognized arguments: ' + ' '.join(remainder))
    root = root_path(args.root)
    if args.command == "doctor":
        return doctor(root, args.json)
    if args.command == "profiles":
        return profile_command(root, "list", None, args.json)
    if args.command == "profile":
        return profile_command(root, args.action, args.name, args.json)
    if args.command == "providers":
        return providers(root, args.json)
    paths = config_for(root).get("paths", {})
    try:
        if args.command == 'preferences':
            print(json.dumps(preferences(root), indent=2))
            return 0
        if args.command == 'configure':
            print(json.dumps(configure(root, args), indent=2))
            return 0
        if args.command == 'start':
            outcome = agent_command(root, preferences(root), args.dry_run)
            if isinstance(outcome, int):
                return outcome
            print(json.dumps(outcome, indent=2))
            return 0
        if args.command == 'av':
            return subprocess.call([sys.executable, str(root / 'tools/av.py'), *((remainder + args.args) or ['--help'])],
                                   env=os.environ | {'AI_CONTENT_STUDIO_ROOT':str(root)})
        if args.command == "demo":
            print(json.dumps(demo(root, paths, args.output), indent=2))
            return 0
        ffmpeg = executable(root, paths, 'ffmpeg')
        if not ffmpeg or not executable(root, paths, 'ffprobe'):
            raise ValueError('FFmpeg and FFprobe are required.')
        result = benchmark(ffmpeg, args.gpu)
        print(json.dumps(result, indent=2))
        if args.apply and result['cpu_fallback']:
            local = read_json(root / '.local/config.json')
            if 'performance_profile' not in local:
                cores, installed_ram, _ = physical_hardware()
                ram = installed_ram or memory_bytes() or 0
                seconds = result['results']['libx264']['seconds']
                profile = ('low_resource' if ram < 16 * 1024**3 or (cores is not None and cores < 4) or seconds > 1.5 else
                           'advanced' if ram >= 64 * 1024**3 and (cores or 0) >= 8 and seconds <= 0.75 else 'balanced')
                profile_command(root, 'set', profile, args.json)
        return 0 if result['encoder'] and (not args.require_cpu or result['cpu_fallback']) else 2
    except (OSError, ValueError, RuntimeError, EOFError, subprocess.SubprocessError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
