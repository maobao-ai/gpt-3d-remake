"""Exercise identity and state changes without scene-specific assumptions."""
from copy import deepcopy
from pathlib import Path
import unittest, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from check_events import evaluate, inventory

class ActionIdentity(unittest.TestCase):
    def setUp(self):
        self.story = dict(total_frames=3, beats=[dict(start=1,end=3,action='Hold and release',relations=['keep','release'])],required=[],identity_checks=['keep','release'])
        self.events=[]
        for name,part,action,states in [('keep','A.R','hold',['held']*3),('release','A.L','release',['held','open','free'])]:
            track=dict(id=name,kind='relation',start=1,end=3)
            binding=dict(actor=part,action=action,target='B.01')
            self.story['required'].append(dict(track,binding=binding,source=states))
            self.events.append(dict(track,observed_binding=deepcopy(binding),render=states.copy()))
    def status(self, name='keep'):
        return evaluate(self.events,self.story)[name]['status']
    def test_matched(self):
        self.assertEqual(self.status(),'PASS')
    def test_side_swap_same_timing(self):
        for ev,part in zip(self.events,['A.L','A.R']): ev['observed_binding']['actor']=part
        self.assertEqual([self.status(n) for n in self.story['identity_checks']],['FAIL','FAIL'])
    def test_wrong_recipient(self):
        self.events[0]['observed_binding']['target']='B.02'
        self.assertEqual(self.status(),'FAIL')
    def test_wrong_function(self):
        self.events[0]['observed_binding']['action']='release'
        self.assertEqual(self.status(),'FAIL')
    def test_occluded(self):
        self.events[0]['observed_binding']['actor']='occluded'
        self.assertEqual(self.status(),'UNVERIFIED')
    def test_missing_observation(self):
        del self.events[0]['observed_binding']
        self.assertEqual(self.status(),'UNVERIFIED')
    def test_missing_partner(self):
        self.events.pop()
        self.assertEqual(self.status('release'),'FAIL')
    def test_contact_lost(self):
        self.events[0]['render'][1]='free'
        self.assertEqual(self.status(),'FAIL')
    def test_untracked_assignment(self):
        self.story['identity_checks'].pop()
        with self.assertRaises(ValueError): inventory(self.story)
    def test_unbound_legacy(self):
        del self.story['identity_checks']
        for row in self.story['required']: del row['binding']
        self.assertEqual(self.status(),'PASS')
    def test_camera_only(self):
        story=dict(total_frames=2,identity_checks=[],identity_reason='camera only',beats=[dict(start=1,end=2,relations=[],action='pan')],required=[dict(id='angle',kind='trajectory',start=1,end=2,source=[0,5],noise=0,tolerance=.1)])
        self.assertIn('angle',inventory(story))

if __name__=='__main__': unittest.main()
