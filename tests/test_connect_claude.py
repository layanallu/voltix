"""The one-step Claude Desktop setup keeps the user's other settings and can be undone."""

import json, tempfile, unittest
from pathlib import Path

from voltix import connect_claude


class ConnectClaude(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "claude_desktop_config.json"

    def run_tool(self, *extra):
        return connect_claude.main(["--config", str(self.path), "--python", r"C:\v\.venv\Scripts\python.exe", *extra])

    def test_adds_voltix_and_keeps_everything_else(self):
        original = {"preferences": {"theme": "dark", "nested": {"a": [1, 2]}},
                    "mcpServers": {"other": {"command": "node", "args": ["x.js"]}}, "path": "C:\\Users\\ليان"}
        self.path.write_text(json.dumps(original, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self.run_tool(), 0)
        config = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(config["preferences"], original["preferences"])
        self.assertEqual(config["path"], original["path"])
        self.assertEqual(config["mcpServers"]["other"], original["mcpServers"]["other"])
        voltix = config["mcpServers"]["voltix"]
        self.assertEqual(voltix["args"], ["-m", "voltix.mcp_server"])
        self.assertEqual(voltix["env"]["PYTHONPATH"], str(connect_claude.ROOT))
        self.assertEqual(voltix["env"]["VOLTIX_SEED_DEMO"], "1")
        backups = list(self.path.parent.glob("claude_desktop_config.json.backup-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(json.loads(backups[0].read_text(encoding="utf-8")), original)
        # Running again updates in place; removing restores the other servers only.
        self.assertEqual(self.run_tool(), 0)
        self.assertEqual(len(json.loads(self.path.read_text(encoding="utf-8"))["mcpServers"]), 2)
        self.assertEqual(self.run_tool("--remove"), 0)
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["mcpServers"], original["mcpServers"])

    def test_creates_a_missing_config(self):
        self.path = Path(self.tmp.name) / "Claude" / "claude_desktop_config.json"
        self.assertEqual(self.run_tool(), 0)
        self.assertIn("voltix", json.loads(self.path.read_text(encoding="utf-8"))["mcpServers"])

    def test_refuses_to_overwrite_broken_json(self):
        self.path.write_text("{ not json", encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.run_tool()
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{ not json")
