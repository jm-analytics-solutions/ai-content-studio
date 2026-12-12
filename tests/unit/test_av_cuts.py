from array import array
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from av import validate_media
from av_cuts import frames_to_cut, retained_spans, transcript_cuts


class CutPlanTests(unittest.TestCase):
    def test_only_standalone_fillers_without_overlapping_words(self):
        def word(text, start, end):
            return dict(text=text, start=start, end=end)
        raw = {'words': [word('«Ehh…»', .2, .5), word('este', .6, .9), word('um producto', 1, 1.6),
                         word('Mmm', 1.4, 1.7), word('¡Ah!', 2, 2.2), word('em', 2.2, 2.4)]}
        self.assertEqual([x['text'] for x in transcript_cuts(raw)], ['«Ehh…»', '¡Ah!'])
        with self.assertRaises(ValueError):
            transcript_cuts({'transcription': []})

    def test_invalid_ranges_and_grid(self):
        cases = [[(math.nan, .1)], [(-.1, .2)], [(1, .1)], [(1, 3.1)], [(1, 1.001)], [(1, 2), (1.2, 2.5)]]
        for intervals in cases:
            with self.subTest(intervals=intervals), self.assertRaises(ValueError):
                frames_to_cut([dict(start=a, end=b) for a, b in intervals], 30, 3, 90)
        self.assertEqual(retained_spans([(0, 5), (10, 15), (15, 20), (89, 90)], 90), [(5, 10), (20, 89)])
        with self.assertRaises(ValueError):
            retained_spans([(0, 90)], 90)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg and FFprobe required')
class CutCliTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='ACS cut prueba á ')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()  # Follow macOS aliases and expand Windows short names.
        self.src = self.root / 'original.mkv'
        self.plan = self.root / 'review.json'
        self.out = self.root / 'preview.mp4'
        # Irregular video PTS outside three white flashes, and audio delayed in the container.
        # Each flash has a matching tone; check their decoded content, not just stream lengths.
        self.ff('-f', 'lavfi', '-i', 'color=black:s=32x32:r=30:d=3', '-itsoffset', '0.2', '-f', 'lavfi', '-i',
                "aevalsrc=0.85*sin(2*PI*440*t)*(gte(n\\,4800)*lt(n\\,9600)+gte(n\\,52800)*lt(n\\,57600)+gte(n\\,105600)*lt(n\\,110400)):s=48000:d=2.8",
                '-vf', "drawbox=color=white:t=fill:enable='between(n,9,11)+between(n,39,41)+between(n,72,74)',"
                       "select='between(n,9,12)+between(n,39,42)+between(n,72,75)+not(mod(n,2))'",
                '-fps_mode', 'vfr', '-c:v', 'libx264', '-c:a', 'pcm_s16le', self.src)

    def ff(self, *args):
        proc = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', *map(str, args)], capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors='replace'))
        return proc.stdout

    def cli(self, *args, ok=True):
        cmd = [sys.executable, str(ROOT / 'tools/acs.py'), 'av', *map(str, args)]
        proc = subprocess.run(cmd, capture_output=True, encoding='utf-8', errors='replace', timeout=60)
        self.assertEqual(proc.returncode, 0 if ok else 2, proc.stderr)
        return json.loads(proc.stdout) if ok else proc.stderr

    def test_render_preserves_flash_to_tone_sync_after_multiple_cuts(self):
        original = self.src.read_bytes()
        transcript = self.root / 'transcript.json'
        transcript.write_text('[{"text":"Ehm...","start":0.7,"end":1.2}]', encoding='utf-8')
        plan = self.cli('cut-plan', self.src, '--transcript', transcript, '--cut', '1.6:2.1', '--output', self.plan)
        self.assertEqual(plan['candidates'], 2)
        self.assertFalse(self.out.exists())
        result = self.cli('cut-render', self.src, '--reviewed-plan', self.plan, '--output', self.out, '--timeout', '15')
        self.assertTrue(result['decoded'])
        self.assertAlmostEqual(result['duration_s'], 2, places=5)

        pixels = self.ff('-i', self.out, '-an', '-pix_fmt', 'gray', '-f', 'rawvideo', '-')
        flash_frames = [i for i in range(len(pixels)//1024) if pixels[i*1024+15*32+15] > 180]
        audio = array('h', self.ff('-i', self.out, '-vn', '-c:a', 'pcm_s16le', '-f', 's16le', '-'))
        if sys.byteorder == 'big':
            audio.byteswap()
        tone_frames = [i for i in range(60) if sum(abs(x) for x in audio[i*1600:(i+1)*1600])/1600 > 6000]
        self.assertEqual(flash_frames, [9, 10, 11, 24, 25, 26, 42, 43, 44])
        self.assertEqual(tone_frames, flash_frames)
        self.assertEqual(self.src.read_bytes(), original)
        written = self.out.read_bytes()
        self.cli('cut-render', self.src, '--reviewed-plan', self.plan, '--output', self.out, ok=False)
        self.assertEqual(self.out.read_bytes(), written)

    def test_rejects_empty_plan_and_wrong_source(self):
        self.cli('cut-plan', self.src, '--output', self.plan)
        err = self.cli('cut-render', self.src, '--reviewed-plan', self.plan, '--output', self.out, ok=False)
        self.assertIn('no contiene cortes', err)
        with self.src.open('ab') as fp:
            fp.write(b'changed source')
        err = self.cli('cut-render', self.src, '--reviewed-plan', self.plan, '--output', self.out, ok=False)
        self.assertIn('original cambi', err)
        self.assertFalse(self.out.exists())

    def test_targeted_frames_and_narrow_duplicate_inventory(self):
        clone = self.root / 'exact copy.mkv'
        clone.write_bytes(self.src.read_bytes())
        different = self.root / 'same size.mkv'
        different.write_bytes(clone.read_bytes()[:-1] + bytes([clone.read_bytes()[-1] ^ 1]))
        nested = self.root / '_analysis'
        nested.mkdir()
        shutil.copyfile(clone, nested / 'generated.mkv')
        result = self.cli('duplicates', self.root, '--type', 'video', '--top-level')
        self.assertEqual(result['scanned'], 3)
        self.assertEqual(result['method'], 'byte-identical-only')
        self.assertEqual([set(map(Path, row['files'])) for row in result['duplicate_groups']], [{self.src, clone}])
        self.assertEqual(self.cli('inspect', self.root, '--type', 'video', '--top-level')['count'], 3)
        out = self.root / 'fotogramas á'
        result = self.cli('frames', self.src, '--samples', '2', '--output', out)
        self.assertEqual([row['seek_s'] for row in result['samples']], [1.0, 2.0])
        self.assertTrue(all((out / row['file']).stat().st_size for row in result['samples']))
        self.cli('frames', self.src, '--output', out, '--at', '0.2', ok=False)
        invalid = self.root / 'invalid'
        self.cli('frames', self.src, '--output', invalid, '--at', 'nan', ok=False)
        self.assertFalse(invalid.exists())

    def test_render_technical_gate_accepts_intentional_silence_not_corruption(self):
        silent = self.root / 'silent.mp4'
        self.ff('-i', self.src, '-an', '-c:v', 'copy', silent)
        checked = validate_media(silent, 20, render_output=True)
        self.assertTrue(checked['checks']['decoded_by_ffmpeg'])
        self.assertFalse(checked['audio_present'])
        self.assertEqual(checked['perceptual_review'], 'pending')
        broken = self.root / 'broken.mp4'
        broken.write_bytes(silent.read_bytes()[:512])
        with self.assertRaises(RuntimeError):
            validate_media(broken, 20, render_output=True)

    def test_media_only_doctor_does_not_require_optional_modules(self):
        env = os.environ.copy()
        for name in ('HYPERFRAMES_PYTHON', 'HYPERFRAMES_WHISPER_PATH', 'HYPERFRAMES_CLI_ENTRY'):
            env.pop(name, None)
        (self.root / 'config.json').write_text('{"name":"media only"}', encoding='utf-8')
        env['AI_CONTENT_STUDIO_ROOT'] = str(self.root)
        proc = subprocess.run([sys.executable, str(ROOT / 'tools/av.py'), 'doctor'], env=env, encoding='utf-8',
                              capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        checks = {x['check']: x for x in json.loads(proc.stdout)['checks']}
        for name in ('whisper_cli', 'hyperframes_cli', 'kokoro_model', 'Python media modules'):
            self.assertFalse(checks[name]['required'])
        self.assertFalse(checks['hyperframes_cli']['ok'])
