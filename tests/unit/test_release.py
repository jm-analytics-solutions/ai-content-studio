import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[2] / 'tools'
sys.path.insert(0,str(TOOLS))
import acs_media


class ReleaseTests(unittest.TestCase):
    def run_cli(self, root, *args, check=True):
        return subprocess.run([sys.executable,str(TOOLS/'acs.py'),'--root',str(root),*args],capture_output=True,text=True,check=check)

    def test_prefs_and_invalid_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.run_cli(root,'configure','--non-interactive','--language','en','--modules','voice')
            value = json.loads(self.run_cli(root,'preferences').stdout)
            self.assertEqual(value['modules'],['media','voice'])
            self.assertEqual(value['language'],'en')
            invalid = self.run_cli(root,'configure','--non-interactive','--agent','pi','--model-provider','provider',check=False)
            self.assertEqual(invalid.returncode,2)
            self.assertEqual(json.loads(self.run_cli(root,'preferences').stdout)['agent'],'terminal')

    def test_gpu_falls_back_to_successful_cpu_probe(self):
        def encode(argv, **kwargs):
            encoder = argv[argv.index('-c:v')+1]
            return subprocess.CompletedProcess(argv,0 if encoder=='libx264' else 1,'','encoder unavailable')
        with patch.object(acs_media.subprocess,'run',side_effect=encode):
            result = acs_media.benchmark('ffmpeg',gpu=True)
        self.assertEqual(result['encoder'],'libx264')
        self.assertTrue(result['cpu_fallback'])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg toolchain missing')
    def test_synthetic_demo_full_encode_decode_no_overwrite(self):
        with tempfile.TemporaryDirectory(prefix='acs demo ') as tmp:
            file = Path(tmp) / 'synthetic.mp4'
            run = self.run_cli(tmp,'demo','--output',str(file))
            data = json.loads(run.stdout)
            self.assertEqual(data['frames'],90)
            self.assertTrue(data['decoded'])
            self.assertTrue(data['synthetic'])
            self.assertLess(data['audio_peak_dbfs'],0)
            original = file.read_bytes()
            self.assertNotEqual(self.run_cli(tmp,'demo','--output',str(file),check=False).returncode,0)
            self.assertEqual(file.read_bytes(),original)


if __name__ == '__main__':
    unittest.main()
