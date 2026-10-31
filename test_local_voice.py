import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import local_voice
import recap
from test_speech import wav_bytes


class Model:
    """Higgs stand-in: counts reference encodes, records generate() arguments"""
    def __init__(self, samples=None):
        self.calls, self.encodes = [], 0
        self.samples = np.ones(4800, dtype=np.float32) * 0.1 if samples is None else np.array(samples, dtype=np.float32)

    def encode_reference_audio(self, path):
        self.encodes += 1
        return object()

    def generate(self, **kwargs):
        self.calls.append(kwargs)
        yield SimpleNamespace(audio=self.samples, sample_rate=48000)


def narrator(folder, voice, transcript='สวัสดีค่ะ'):
    (folder / f'{voice}.wav').write_bytes(wav_bytes())
    (folder / f'{voice}.txt').write_text(transcript, encoding='utf-8')


@unittest.skipUnless(recap.MAC, "เสียง Higgs (mlx-audio) มีเฉพาะ Mac")
class LocalVoiceTests(unittest.TestCase):
    def setUp(self):
        codes = patch.dict(local_voice._codes, clear=True)
        codes.start()
        self.addCleanup(codes.stop)

    def test_every_scene_reuses_one_encoded_reference_voice(self):
        model = Model()
        with tempfile.TemporaryDirectory() as d, patch.object(local_voice, 'VOICE_DIR', Path(d)), \
                patch.object(local_voice, 'load_model', return_value=model):
            narrator(Path(d), 'local-female', 'สวัสดีค่ะ วันนี้')
            for i in (1, 2):
                out = Path(d) / f'part{i}.wav'
                local_voice.synthesize(f'ประโยคที่ {i}', 'local-female', 'warm and suspenseful', out)
                with wave.open(str(out), 'rb') as audio:
                    self.assertEqual(audio.getframerate(), 48000)
                    self.assertEqual(audio.getnframes(), 4800)
        self.assertEqual(model.encodes, 1, 'เข้ารหัสเสียงต้นแบบครั้งเดียว ทุกฉากใช้ชุดเดียวกัน = เสียงคนเดิม')
        self.assertIs(model.calls[0]['ref_audio_codes'], model.calls[1]['ref_audio_codes'])
        self.assertTrue(all(c['ref_text'] == 'สวัสดีค่ะ วันนี้' for c in model.calls))

    def test_style_notes_are_not_spoken(self):
        model = Model()
        with tempfile.TemporaryDirectory() as d, patch.object(local_voice, 'VOICE_DIR', Path(d)), \
                patch.object(local_voice, 'load_model', return_value=model):
            narrator(Path(d), 'local-female')
            local_voice.synthesize('คืนนั้นมีเสียงเคาะประตู', 'local-female', 'ลุ้นแต่ไม่ตะโกน', Path(d) / 'out.wav')
        self.assertEqual(model.calls[0]['text'], 'คืนนั้นมีเสียงเคาะประตู')

    def test_missing_reference_transcript_is_an_error(self):
        with tempfile.TemporaryDirectory() as d, patch.object(local_voice, 'VOICE_DIR', Path(d)), \
                patch.object(local_voice, 'load_model', return_value=Model()):
            (Path(d) / 'local-male.wav').write_bytes(wav_bytes())
            with self.assertRaises(FileNotFoundError):
                local_voice.synthesize('ข้อความ', 'local-male', 'warm', Path(d) / 'out.wav')

    def test_invalid_or_silent_audio_is_not_published(self):
        for samples in ([float('nan')], [0.0, 0.0], []):
            with self.subTest(samples=samples), tempfile.TemporaryDirectory() as d, \
                    patch.object(local_voice, 'VOICE_DIR', Path(d)), \
                    patch.object(local_voice, 'load_model', return_value=Model(samples)):
                narrator(Path(d), 'local-male')
                out = Path(d) / 'bad.wav'
                with self.assertRaises(RuntimeError):
                    local_voice.synthesize('ข้อความ', 'local-male', 'อบอุ่น', out)
                self.assertFalse(out.exists())

    def test_incomplete_cached_model_downloads_missing_tokenizer_files(self):
        with tempfile.TemporaryDirectory() as d, patch.object(local_voice, '_model', None):
            folder = Path(d)
            (folder / 'model.safetensors').write_bytes(b'weights')
            ready = object()

            def snapshot(repo, **kwargs):
                if not kwargs.get('local_files_only'):
                    for name in ('config.json', 'tokenizer.json', 'tokenizer_config.json', 'special_tokens_map.json'):
                        (folder / name).write_text('{}')
                return str(folder)

            def load(path, **kwargs):
                self.assertEqual(kwargs.get("model_type"), "higgs_audio_v3")
                if not (Path(path) / 'tokenizer.json').is_file():
                    raise FileNotFoundError('tokenizer.json')
                return ready

            with patch('huggingface_hub.snapshot_download', side_effect=snapshot), \
                    patch('mlx_audio.tts.utils.load_model', side_effect=load):
                self.assertIs(local_voice.load_model(), ready)

    def test_reference_voice_change_invalidates_cached_speech(self):
        with tempfile.TemporaryDirectory() as d, patch.object(local_voice, 'VOICE_DIR', Path(d)):
            reference = Path(d) / 'local-male.wav'
            reference.write_bytes(b'voice one')
            first = local_voice.cache_tag('local-male')
            reference.write_bytes(b'voice two')
            self.assertNotEqual(first, local_voice.cache_tag('local-male'))

    def test_resume_reuses_finished_audio_and_releases_model_after_failure(self):
        plan = {'title': 'เรื่อง', 'narrator': {'gender': 'female', 'style': 'warm'}, 'segments': [
            {'lines': ['ฉากแรก']}, {'lines': ['ฉากสอง']}]}
        calls = []

        def speak(text, voice, style, path):
            calls.append((text, voice))
            if len(calls) == 2:
                raise RuntimeError('model temporarily unavailable')
            Path(path).write_bytes(wav_bytes())

        with tempfile.TemporaryDirectory() as d, patch.object(local_voice, 'synthesize', speak), \
                patch.object(local_voice, 'release') as release:
            with self.assertRaises(recap.NarrationPaused):
                recap.prepare_audio(Path(d), plan, 'auto', log=lambda m: None)
            self.assertEqual(release.call_count, 1)
            paths = recap.prepare_audio(Path(d), plan, 'auto', log=lambda m: None)
            self.assertEqual(len(calls), 3)
            self.assertTrue(all(path.exists() for path in paths))
            self.assertTrue(all(voice == 'local-female' for _, voice in calls))
            self.assertEqual(release.call_count, 2)


    def test_local_speech_is_sped_up_and_speed_is_part_of_the_cache_key(self):
        def speak(text, voice, style, path):
            with wave.open(str(path), 'wb') as audio:
                audio.setnchannels(1), audio.setsampwidth(2), audio.setframerate(24000)
                audio.writeframes(b'\x10\x00' * 24000)  # 1 วินาที

        with tempfile.TemporaryDirectory() as d, patch.object(local_voice, 'synthesize', speak):
            out = Path(d) / 'speech.mp3'
            recap.tts('ข้อความ', 'local-male', out)
            self.assertAlmostEqual(recap.duration(out), 1 / recap.SPEECH_SPEED, delta=0.08)
            with patch.object(recap, 'SPEECH_SPEED', 1.5):
                faster = recap.speech_path(Path(d), 'ข้อความ', 'local-male', 's')
            self.assertNotEqual(faster, recap.speech_path(Path(d), 'ข้อความ', 'local-male', 's'))

    def test_higgs_clips_get_the_license_credit(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            with patch.object(recap, 'OUT', root / 'out'), patch.object(recap, 'FINAL', root / 'final'), \
                    patch.object(recap, 'HISTORY', root / 'history.txt'):
                finals = {}
                for voice in ('local-male', 'local-female'):
                    work = root / 'out' / f'story-{voice}'
                    work.mkdir(parents=True)
                    (work / 'recap.mp4').write_bytes(b'video')
                    finals[voice] = recap.finalize(work / 'recap.mp4', {'title': f'เรื่อง {voice}'}, voice, 'เรื่องเล่า', '', '-', voice)
            for final in finals.values():
                self.assertIn(local_voice.CREDIT, final.with_suffix('.txt').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
