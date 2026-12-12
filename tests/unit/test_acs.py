import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
ACS = ROOT / "tools" / "acs.py"


class PortableCliTests(unittest.TestCase):
    def test_portable_config_contains_no_absolute_machine_paths(self):
        data = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        paths = data.get("paths", {})
        def is_absolute_path(value):
            text = str(value)
            return text.startswith("/") or (len(text) > 2 and text[1] == ":" and text[2] in "\\\\/")
        self.assertTrue(all(not is_absolute_path(value) for value in paths.values()))
        self.assertFalse(data.get("providers", {}).get("vidiq", {}).get("enabled", True))

    def test_config_overrides_are_local_and_layered(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config.json").write_text('{"name":"portable","paths":{"ffmpeg":"ffmpeg"}}', encoding="utf-8")
            (root / "config.local.json").write_text('{"paths":{"ffmpeg":"custom-ffmpeg"}}', encoding="utf-8")
            config = json.loads(subprocess.check_output([sys.executable, str(ACS), "--root", tmp, "--json", "providers"], text=True))
            self.assertIn("vidiq", config)
            probe = 'import sys; sys.path.insert(0,sys.argv[1]); from acs import config_for; from pathlib import Path; print(config_for(Path(sys.argv[2]))["paths"]["ffmpeg"])'
            output = subprocess.check_output([sys.executable, '-c', probe, str(ACS.parent), tmp], text=True)
            self.assertEqual(output.strip(), 'custom-ffmpeg')

    def test_legacy_root_does_not_redirect_a_public_entry_point(self):
        sys.path.insert(0,str(ACS.parent))
        from acs import root_path
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'AV_FRAMEWORK_ROOT':tmp}, clear=True):
            self.assertEqual(root_path(None),ROOT.resolve())
            self.assertEqual(root_path(tmp),Path(tmp).resolve())

    def test_runtime_resolution_reuses_local_binaries_without_path(self):
        sys.path.insert(0, str(ACS.parent))
        from acs_media import runtime_path
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'PATH':''}, clear=True):
            root = Path(tmp).resolve()
            engine = root/'.runtime/hyperframes/node_modules/hyperframes/bin/hyperframes.mjs'
            engine.parent.mkdir(parents=True)
            engine.touch()
            encoder = root/'bin/fake ffmpeg.exe'
            encoder.parent.mkdir()
            encoder.touch()
            if os.name!='nt':
                self.assertIsNone(runtime_path(root, {'ffmpeg':str(encoder)}, 'ffmpeg'))
                encoder.chmod(0o700)
            self.assertEqual(Path(runtime_path(root, {}, 'hyperframes_cli')), engine)
            self.assertEqual(Path(runtime_path(root, {'ffmpeg':'bin/fake ffmpeg.exe'}, 'ffmpeg')), encoder)
            with patch.dict(os.environ, {'FFMPEG':str(root/'explicit but missing.exe')}):
                self.assertIsNone(runtime_path(root, {'ffmpeg':'bin/fake ffmpeg.exe'}, 'ffmpeg'))

    def test_portable_root_doctor_and_profiles_do_not_need_installation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "tools" / "acs.py").write_text("# portable test marker\n", encoding="utf-8")
            (root / "profiles").mkdir()
            (root / "config.json").write_text('{"name":"portable","paths":{},"providers":{}}', encoding="utf-8")
            # Run this installed checkout's CLI against an isolated framework root.
            result = subprocess.run([sys.executable, str(ACS), "--root", tmp, "--json", "doctor"], capture_output=True, text=True, check=False)  # returncode asserted below
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["status"], "ready")
            self.assertEqual(payload["root"], str(root.resolve()))
            self.assertFalse((root / ".local").exists())

    def test_private_profile_and_campaign_paths_are_ignored(self):
        ignored = ["config.local.json", "brands/private-sources.json", "brands/example/brand.json", "campaigns/example/campaign/campaign.json"]
        for path in ignored:
            result = subprocess.run(["git", "check-ignore", "--quiet", path], cwd=ROOT, check=False)
            self.assertEqual(result.returncode, 0, f"Expected Git to ignore {path}")
        template = subprocess.run(["git", "check-ignore", "--quiet", "brands/template/brand.example.json"], cwd=ROOT, check=False)
        self.assertNotEqual(template.returncode, 0, "Generic schema template should remain distributable")

    def test_profile_selection_writes_only_local_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "config.json").write_text('{"name":"portable"}', encoding="utf-8")
            result = subprocess.run([sys.executable, str(ACS), "--root", tmp, "profile", "set", "low_resource"], capture_output=True, text=True, check=False)  # returncode asserted below
            self.assertEqual(result.returncode, 0, result.stderr)
            local = json.loads((root / ".local" / "config.json").read_text(encoding="utf-8"))
            self.assertEqual(local["performance_profile"], "low_resource")
            self.assertFalse((root / "config.json").read_text(encoding="utf-8").find("low_resource") >= 0)


if __name__ == "__main__":
    unittest.main()
