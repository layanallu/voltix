"""Add (or remove) the Voltix MCP server in Claude Desktop's config, with this folder's paths.

    python -m voltix.connect_claude            # add or update "voltix"
    python -m voltix.connect_claude --remove   # take it out again

It keeps everything else in the file, writes a backup next to it first, and refuses
to touch a file that isn't valid JSON. Claude Desktop must be closed, because it
rewrites the file while it runs.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "voltix"


def config_paths() -> list[Path]:
    """Every Claude Desktop config this machine uses. The Microsoft Store build keeps its own copy."""
    home = Path.home()
    if sys.platform == "win32":
        found = [Path(p) for p in glob.glob(os.path.expandvars(
            r"%LOCALAPPDATA%\Packages\AnthropicPBC.Claude_*\LocalCache\Roaming\Claude"))]
        standard = Path(os.path.expandvars(r"%APPDATA%\Claude"))
        if standard.is_dir() or not found:
            found.append(standard)
        return [d / "claude_desktop_config.json" for d in found]
    if sys.platform == "darwin":
        return [home / "Library/Application Support/Claude/claude_desktop_config.json"]
    return [home / ".config/Claude/claude_desktop_config.json"]


def claude_running() -> bool:
    try:
        if sys.platform == "win32":
            # Only the desktop app: Claude Code is also claude.exe, but lives elsewhere.
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-Process claude -ErrorAction SilentlyContinue | Where-Object { $_.Path -match 'AnthropicClaude|AnthropicPBC' } | Measure-Object | ForEach-Object Count"],
                capture_output=True, text=True, timeout=20).stdout
            return out.strip() not in ("", "0")
        return subprocess.run(["pgrep", "-x", "Claude"], capture_output=True, timeout=10).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def server_entry(python: str) -> dict:
    return {
        "command": python,
        "args": ["-m", "voltix.mcp_server"],
        "env": {
            "PYTHONPATH": str(ROOT),
            "VOLTIX_DB": str(ROOT / "runtime" / "voltix.sqlite"),
            "VOLTIX_SEED_DEMO": "1",
            "PYTHONUTF8": "1",
        },
    }


def update(path: Path, entry: dict | None) -> str:
    """Add entry under mcpServers.voltix (or remove it when entry is None). Returns what happened."""
    config: dict = {}
    if path.exists() and path.read_text(encoding="utf-8").strip():
        try:
            config = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path} is not valid JSON ({exc}). Fix or delete it, then run this again.")
        if not isinstance(config, dict):
            raise SystemExit(f"{path} does not hold a JSON object. Fix or delete it, then run this again.")
        backup = path.with_name(path.name + ".backup-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(path, backup)
    servers = config.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
    if entry is None:
        if NAME not in servers:
            return "not present"
        servers.pop(NAME)
        result = "removed"
    else:
        result = "updated" if NAME in servers else "added"
        servers[NAME] = entry
    config["mcpServers"] = servers
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--remove", action="store_true", help="remove Voltix from Claude Desktop")
    parser.add_argument("--config", type=Path, help="config file to change (default: find Claude Desktop's)")
    parser.add_argument("--python", default=sys.executable, help="Python that runs the server (default: this one)")
    args = parser.parse_args(argv)
    if args.config is None and claude_running():
        print("Claude Desktop is open. Quit it first (tray icon > Quit, or Cmd+Q on a Mac), then run this again.")
        return 2
    entry = None if args.remove else server_entry(args.python)
    for path in [args.config] if args.config else config_paths():
        print(f"{update(path, entry)}: {path}")
    if not args.remove:
        print("Open Claude Desktop. Voltix appears under Settings > Developer (or Extensions) as running.")
        print("Try: \"Show my orders, my number is 0500000001\", then the access code 246810.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
