"""Local cues must be checked independently of the overall action."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import check_events as gate


class Details(unittest.TestCase):
    def setUp(self):
        self.story = {
            'total_frames': 5,
            'identity_checks': [], 'identity_reason': 'Single subject in close-up',
            'beats': [
                dict(start=1, end=2, action='Lift', relations=[], details=['eyes', 'tear']),
                dict(start=3, end=5, action='Pause', relations=[], details=['eyes', 'tear']),
            ],
            'required': [
                dict(id='eyes', kind='gesture', start=1, end=5, detail='Eye aperture',
                     source=['low', 'open', 'wide', 'wide', 'wide']),
                dict(id='tear', kind='visibility', start=1, end=5, detail='Tear under eyelid',
                     source=['dry', 'dry', 'forming', 'full', 'full']),
            ],
            'cues': [dict(effect='reaction', start=1, end=5, evidence=['eyes', 'tear'])],
        }
        self.observed = [
            dict(id='eyes', kind='gesture', start=1, end=5,
                 render=['low', 'open', 'wide', 'wide', 'wide']),
            dict(id='tear', kind='visibility', start=1, end=5,
                 render=['dry', 'dry', 'forming', 'full', 'full']),
        ]

    def test_correct_stages(self):
        self.assertEqual(gate.evaluate(self.observed, self.story)['tear']['status'], 'PASS')

    def test_wrong_onset_or_direction(self):
        for stages, first in [(['dry'] * 5, 3), (['full'] * 5, 1),
                              (['dry', 'forming', 'full', 'full', 'full'], 2),
                              (['full', 'full', 'forming', 'dry', 'dry'], 1),
                              (['dry', 'dry', 'full', 'full', 'full'], 3),
                              (['dry', 'dry', 'forming', 'full', 'dry'], 5)]:
            with self.subTest(stages=stages):
                self.observed[1]['render'] = stages
                r = gate.evaluate(self.observed, self.story)
                self.assertEqual(r['eyes']['status'], 'PASS')
                self.assertEqual((r['tear']['status'], r['tear']['first']), ('FAIL', first))

    def test_old_output_missing_track(self):
        self.assertEqual(gate.evaluate(self.observed[:1], self.story)['tear']['status'], 'FAIL')

    def test_expression_cannot_be_substituted(self):
        self.observed[0]['render'] = ['low'] * 5
        report = gate.evaluate(self.observed, self.story)
        self.assertEqual(report['eyes']['status'], 'FAIL')
        self.assertEqual(report['tear']['status'], 'PASS')

    def test_uncertain_frame(self):
        self.observed[1]['render'][2] = None
        self.assertEqual(gate.evaluate(self.observed, self.story)['tear']['status'], 'UNVERIFIED')

    def test_missing_after_cut(self):
        self.story['beats'][1]['details'] = ['eyes']
        with self.assertRaises(ValueError):
            gate.inventory(self.story)

    def test_crossing_interval(self):
        self.story['required'][1].update(start=3, source=['forming', 'full', 'full'])
        with self.assertRaises(ValueError):
            gate.inventory(self.story)
        self.story['beats'][0]['details'] = ['eyes']
        gate.inventory(self.story)

    def test_empty_or_invalid_track(self):
        for links in ([], ['eyes', 'eyes'], ['eyes', 'unknown'], 'eyes'):
            with self.subTest(links=links):
                self.story['beats'][0]['details'] = links
                with self.assertRaises(ValueError):
                    gate.inventory(self.story)

    def test_explicit_override_preserves_reference(self):
        cue = self.story['required'][1]
        cue['user_override'] = dict(instruction='start full and fade',
                                    expected=['full', 'full', 'forming', 'dry', 'dry'])
        self.assertEqual(gate.evaluate(self.observed, self.story)['tear']['status'], 'FAIL')
        self.observed[1]['render'] = ['full', 'full', 'forming', 'dry', 'dry']
        result = gate.evaluate(self.observed, self.story)['tear']
        self.assertEqual((result['status'], result['compared_to']), ('PASS', 'user_override'))
        self.assertEqual(cue['source'], ['dry', 'dry', 'forming', 'full', 'full'])

    def test_render_cannot_override_reference(self):
        self.observed[1]['user_override'] = dict(instruction='change after render',
                                                 expected=['dry'] * 5)
        self.assertEqual(gate.evaluate(self.observed, self.story)['tear']['status'], 'FAIL')

    def test_invalid_override_rejected(self):
        for target in [dict(instruction='', expected=['dry'] * 5),
                       dict(instruction='short', expected=['dry']),
                       dict(instruction='wrong kind', expected=[0] * 5),
                       dict(instruction='extra field', expected=['dry'] * 5, timing=50)]:
            with self.subTest(target=target):
                self.story['required'][1]['user_override'] = target
                with self.assertRaises(ValueError):
                    gate.inventory(self.story)

    def test_freeze_and_legacy(self):
        for row in self.story['required']:
            del row['detail']
        for beat in self.story['beats']:
            del beat['details']
        self.assertEqual(gate.evaluate(self.observed, self.story)['eyes']['status'], 'PASS')
        with tempfile.TemporaryDirectory() as work:
            d = Path(work)
            def freeze():
                (d / 'story').write_text(json.dumps(self.story), encoding='utf8')
                return subprocess.run([sys.executable, '-B', str(SCRIPTS / 'check_events.py'),
                                       '--preflight', '--story', 'story', '--reference', 'story',
                                       '--freeze', 'lock'], cwd=d, capture_output=True).returncode
            self.assertEqual(freeze(), 2)
            for beat in self.story['beats']:
                beat['details'] = []
            self.assertEqual(freeze(), 2)
            self.story['details_reason'] = 'No other local cues after inspection'
            self.assertEqual(freeze(), 0)


if __name__ == '__main__':
    unittest.main()
