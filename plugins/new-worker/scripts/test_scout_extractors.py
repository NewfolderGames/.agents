#!/usr/bin/env python3
"""Unit tests for data-driven symbol, doc-comment, and entry-point extractors."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from scout.commands import run_prescan
from scout.extractors import (
    MAX_EXTRACT_FILE_BYTES,
    MAX_SUMMARY_CHARS,
    VALID_ENTRYPOINT_KINDS,
    extract_file,
    summarize_doc_comment,
)
from test_scout_helpers import _git, _init_git_repo, _write_files


class ScoutExtractorsTests(unittest.TestCase):
    def test_doc_comment_truncation_and_tag_stripping(self) -> None:
        long_jsdoc = (
            "/**\n"
            " * Updates a store item price and validates inventory stock across regional warehouses "
            "with deterministic concurrency checks and audit logging.\n"
            " * Second sentence should not appear.\n"
            " * @param itemId The target identifier.\n"
            " * @throws ValidationError When payload is invalid.\n"
            " * @example updateItem('123')\n"
            " */\n"
        )
        summary = summarize_doc_comment(long_jsdoc)
        self.assertLessEqual(len(summary), MAX_SUMMARY_CHARS)
        self.assertTrue(summary.endswith("..."))
        self.assertNotIn("@param", summary)
        self.assertNotIn("@throws", summary)
        self.assertNotIn("@example", summary)
        self.assertNotIn("Second sentence", summary)

        xml_doc = (
            "/// <summary>Loads player inventory slots from disk. Second sentence ignored.</summary>\n"
            "/// <param name=\"slotId\">Slot index</param>\n"
        )
        self.assertEqual(
            summarize_doc_comment(xml_doc),
            "Loads player inventory slots from disk.",
        )

    def test_multi_language_extraction_and_strict_entrypoint_kinds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "polyglot"
            repo.mkdir()
            _init_git_repo(repo)
            _write_files(
                repo,
                {
                    "src/api/items.ts": (
                        "/**\n"
                        " * Updates one store item.\n"
                        " * @param id Item identifier.\n"
                        " */\n"
                        "export async function updateStoreItem(id: string) { return id; }\n"
                        "router.put('/v1/items/:id', updateStoreItem);\n"
                    ),
                    "bin/cli.js": (
                        "#!/usr/bin/env node\n"
                        "/** Runs the repo CLI. */\n"
                        "program.command('build');\n"
                    ),
                    "src/bin/tool.rs": (
                        "/// Launches the Rust worker binary.\n"
                        "pub fn main() {}\n"
                        "#[get(\"/health\")]\n"
                        "pub async fn health_check() {}\n"
                    ),
                    "cmd/server/main.go": (
                        "package main\n"
                        "// Starts the HTTP server.\n"
                        "func main() {\n"
                        "    mux.HandleFunc(\"/v1/ping\", ping)\n"
                        "}\n"
                    ),
                    "src/main/java/App.java": (
                        "/** Java Spring entry point. */\n"
                        "public class App {\n"
                        "    public static void main(String[] args) {}\n"
                        "    @GetMapping(\"/v1/orders\")\n"
                        "    public String listOrders() { return \"ok\"; }\n"
                        "}\n"
                    ),
                    "src/main/kotlin/Main.kt": (
                        "/** Kotlin launcher. */\n"
                        "fun main() {}\n"
                    ),
                    "scripts/server.py": (
                        '"""Python API service.\n\nArgs:\n    none\n"""\n'
                        "@app.post('/v1/jobs')\n"
                        "def create_job():\n"
                        '    """Creates a background job.\n\n    Returns:\n        Job id.\n    """\n'
                        "    return 1\n"
                    ),
                },
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: add polyglot sources")

            ir = run_prescan(repo, is_git=True)
            self.assertTrue(ir.entrypoints)
            for ep in ir.entrypoints:
                self.assertIn(ep.kind, VALID_ENTRYPOINT_KINDS)
                self.assertNotEqual(ep.kind, "export")

            paths_seen = {ep.path for ep in ir.entrypoints}
            self.assertIn("src/api/items.ts", paths_seen)
            self.assertIn("bin/cli.js", paths_seen)
            self.assertIn("src/bin/tool.rs", paths_seen)
            self.assertIn("cmd/server/main.go", paths_seen)
            self.assertIn("src/main/java/App.java", paths_seen)
            self.assertIn("src/main/kotlin/Main.kt", paths_seen)
            self.assertIn("scripts/server.py", paths_seen)

            py_ep = next(ep for ep in ir.entrypoints if ep.path == "scripts/server.py")
            self.assertEqual(py_ep.summary, "Creates a background job.")

    def test_csharp_aspnet_unity_godot_and_scoped_bin_exclusion(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "csharp-game"
            repo.mkdir()
            _init_git_repo(repo)
            _write_files(
                repo,
                {
                    "Game.sln": "Microsoft Visual Studio Solution File\n",
                    "Game.csproj": "<Project Sdk=\"Microsoft.NET.Sdk\"></Project>\n",
                    "ProjectSettings/ProjectVersion.txt": "m_EditorVersion: 6000.0.1f1\n",
                    "Packages/manifest.json": '{"dependencies": {}}\n',
                    "Assets/Scripts/Game.asmdef": '{"name": "Game"}\n',
                    "project.godot": "config_version=5\n",
                    "Program.cs": (
                        "/// <summary>Bootstraps the ASP.NET API.</summary>\n"
                        "var app = WebApplication.Create();\n"
                        "app.MapGet(\"/api/status\", () => \"ok\");\n"
                    ),
                    "Controllers/ItemController.cs": (
                        "public class ItemController {\n"
                        "    /// <summary>Fetches one catalog item.</summary>\n"
                        "    [HttpGet(\"/api/items/{id}\")]\n"
                        "    public string GetItem(int id) { return \"x\"; }\n"
                        "}\n"
                    ),
                    "Assets/Scripts/InventoryController.cs": (
                        "/// <summary>Manages player inventory UI.</summary>\n"
                        "public class InventoryController : MonoBehaviour {\n"
                        "    public void Refresh() {}\n"
                        "}\n"
                    ),
                    "Assets/Scripts/InventoryController.cs.meta": "fileFormatVersion: 2\n",
                    "Godot/PlayerNode.cs": (
                        "/// <summary>Drives player movement.</summary>\n"
                        "public partial class PlayerNode : CharacterBody2D {\n"
                        "    public override void _Ready() {}\n"
                        "}\n"
                    ),
                    "bin/Debug/net8.0/Generated.cs": "public class NoiseBin {}\n",
                    "obj/Debug/Temp.cs": "public class NoiseObj {}\n",
                    "Library/PackageCache/Noise.cs": "public class NoiseLib {}\n",
                    ".godot/mono/Temp.cs": "public class NoiseGodot {}\n",
                },
            )
            _git(repo, "add", ".")
            _git(repo, "commit", "-m", "feat: add csharp unity godot fixtures")

            ir = run_prescan(repo, is_git=True)
            manifest_paths = {m.path for m in ir.manifests.packages}
            self.assertIn("Game.sln", manifest_paths)
            self.assertIn("Game.csproj", manifest_paths)
            self.assertIn("ProjectSettings/ProjectVersion.txt", manifest_paths)
            self.assertIn("Packages/manifest.json", manifest_paths)
            self.assertIn("Assets/Scripts/Game.asmdef", manifest_paths)
            self.assertIn("project.godot", manifest_paths)

            ep_paths = {ep.path for ep in ir.entrypoints}
            self.assertIn("Program.cs", ep_paths)
            self.assertIn("Controllers/ItemController.cs", ep_paths)
            self.assertIn("Assets/Scripts/InventoryController.cs", ep_paths)
            self.assertIn("Godot/PlayerNode.cs", ep_paths)

            # Scoped C#/Unity/Godot build directories must be excluded.
            self.assertNotIn("bin/Debug/net8.0/Generated.cs", ep_paths)
            self.assertNotIn("obj/Debug/Temp.cs", ep_paths)
            self.assertNotIn("Library/PackageCache/Noise.cs", ep_paths)
            self.assertNotIn(".godot/mono/Temp.cs", ep_paths)

    def test_oversized_file_skipped_and_recorded_in_truncation_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "oversized"
            repo.mkdir()
            huge_body = "// " + ("a" * (MAX_EXTRACT_FILE_BYTES + 1024)) + "\nexport function main() {}\n"
            _write_files(repo, {"src/huge.ts": huge_body})

            truncations: list[str] = []
            extracted = extract_file(repo, "src/huge.ts", truncations)
            self.assertIsNone(extracted)
            self.assertTrue(any("oversized_file_skipped:src/huge.ts" in ev for ev in truncations))

    def test_go_router_ignores_query_and_header_get_calls(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "go-routes"
            repo.mkdir()
            _write_files(
                repo,
                {
                    "app/web/handler.go": (
                        "package web\n"
                        "func Attach(r Router, w ResponseWriter, req *Request) {\n"
                        '    _ = req.URL.Query().Get("stb_sn")\n'
                        '    _ = req.Header.Get("Authorization")\n'
                        '    _, _ = http.Get("https://example.com/health")\n'
                        '    r.Get("/v1/stations", listStations)\n'
                        '    mux.HandleFunc("POST /v1/ping", ping)\n'
                        "}\n"
                    )
                },
            )
            truncations: list[str] = []
            extracted = extract_file(repo, "app/web/handler.go", truncations)
            self.assertIsNotNone(extracted)
            assert extracted is not None
            labels = [ep.label for ep in extracted.entrypoints]
            self.assertEqual(labels, ["GET /v1/stations", "HTTP POST /v1/ping"])


if __name__ == "__main__":
    unittest.main()
