"""Check local review coverage independently of timing and beat-level approval."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import check_events as gate


class RiskChecks(unittest.TestCase):
    def setUp(self):
        self.story = dict(
            total_frames=4, identity_checks=[], identity_reason='Appearance only',
            beats=[dict(start=1, end=4, action='Turn', relations=[], details=['rim', 'glare'])],
            required=[dict(id='rim', kind='visibility', start=1, end=4, detail='edge',
                           risk='Rim may flicker', source=['visible'] * 4),
                      dict(id='glare', kind='visibility', start=2, end=3, detail='reflection',
                           risk='Reflection may slide', source=['left', 'centre'])],
            cues=[], cues_reason='Material study')
        self.records = dict(
            rim=dict(start=1, end=4, close_up='Continuous edge', playback='Stable on turn',
                     evidence='rim comparison, frames 1-4', status='PASS'),
            glare=dict(start=2, end=3, close_up='Highlight crosses the bevel',
                       playback='Smooth motion', evidence='angle strip, frames 2-3', status='PASS'))

    def test_partial_or_stale_region_review(self):
        for field in ('start', 'end', 'close_up', 'playback', 'evidence', 'status'):
            with self.subTest(field=field):
                change = 1 if field == 'start' else 4 if field == 'end' else ''
                items = dict(self.records, glare=dict(self.records['glare'], **{field: change}))
                with self.assertRaisesRegex(ValueError, 'glare'):
                    gate.review_risks(self.story, dict(risk_reviews=items))

    def test_unverified_region(self):
        self.records['rim']['status'] = 'UNVERIFIED'
        with self.assertRaisesRegex(ValueError, 'rim'):
            gate.review_risks(self.story, dict(risk_reviews=self.records))

    def test_empty_risk_description(self):
        self.story['required'][0]['risk'] = '  '
        with self.assertRaisesRegex(ValueError, 'rim'):
            gate.inventory(self.story)

    def test_unmarked_legacy(self):
        for track in self.story['required']:
            del track['risk']
        self.assertEqual(gate.review_risks(self.story, {}), [])

    def test_cli_passing_beats_do_not_mask_local_defects(self):
        with tempfile.TemporaryDirectory() as work:
            def run(expected, *args):
                proc = subprocess.run([sys.executable, '-B', str(SCRIPTS / 'check_events.py'),
                                       '--story', 'story', '--reference', 'reference', *args],
                                      cwd=work, capture_output=True, encoding='utf8')
                self.assertEqual(proc.returncode, expected, proc.stdout + proc.stderr)
                return json.loads(proc.stdout)

            def save(file, value):
                (Path(work) / file).write_text(json.dumps(value), encoding='utf8')

            save('story', self.story)
            save('reference', 'source')
            save('render', 'version one')
            frozen = run(0, '--preflight', '--freeze', 'lock')
            self.assertEqual(set(frozen['risk_tracks']), {'rim', 'glare'})
            save('events', [dict(id='rim', kind='visibility', start=1, end=4,
                                 render=['visible'] * 4),
                            dict(id='glare', kind='visibility', start=2, end=3,
                                 render=['left', 'centre'])])
            args = ['events', '--lock', 'lock', '--render', 'render']
            draft = run(2, *args)
            review = dict(hashes=draft['hashes'], beats=[dict(start=1, end=4,
                          source_observation='Turning object', render_observation='Turn visible',
                          status='PASS')], risk_reviews={'rim': self.records['rim']})
            args += ['--review', 'review']
            save('review', review)
            self.assertIn('glare', run(2, *args)['reason'])
            review['risk_reviews'] = self.records
            self.records['glare']['status'] = 'FAIL'
            save('review', review)
            self.assertEqual(run(1, *args)['review_failed_risks'], ['glare'])
            self.records['glare']['status'] = 'PASS'
            save('review', review)
            self.assertEqual(run(0, *args)['review_failed_risks'], [])
            save('render', 'changed after review')
            run(2, *args)


if __name__ == '__main__':
    unittest.main()
