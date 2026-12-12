"""Transit countdown deadline (build 77).

Same timing as the extraction deadline latch (build 68): a transit countdown read on >=3
decrements into its last second gives an expected zero. UI last seen no earlier than 0.3 s
before that zero and gone within 2.5 s after it is transit loading, even when no fade is
confirmed (fade starting late, inventory open). UI lost earlier, or a countdown abandoned
mid-way (walked out of the zone), is still judged by the death lanes.
"""
import os,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,os.environ.get('ID486_SRC') or str(ROOT/'src'))
import numpy as np
from detector import Gate
from decision import DecisionEngine

HUD=dict(combat_score=.8,body_shape=.8,bar_frames=.8,label_shape=.8,color=.8)
GONE=dict(combat_score=0.,body_shape=0.,bar_frames=0.,label_shape=0.,color=0.)
TOP=np.zeros((240,1920,3),dtype=np.uint8)   # no structure: fade watchers never confirm
NO_BADGE=dict(badge_observed=True,countdown=False,menu=False)


def engine():
    g=Gate(delay_ms=300);g.max_observation_gap=.35;g.arm((1,1),features=HUD);return DecisionEngine(g)


def badge(v):return dict(countdown=True,kind='countdown',value=round(v,1),badge_observed=True)


def step(e,t,features=HUD,transfer=None,extraction=None):
    return e.step(t,(features['label_shape'],features['combat_score']),dict(features),0.,{},TOP,
                  transfer if transfer is not None else NO_BADGE,extraction or {})


def countdown(e,start=6.,stop=.2,dt=.3):
    """Feed a decreasing transit countdown down to `stop`; returns (last reading time, expected zero)."""
    t=0.;v=start;last=None;value=None
    while v>=stop-1e-9:
        step(e,t,transfer=badge(v));last=t;value=round(v,1);t=round(t+dt,3);v=round(v-dt,3)
    return last,last+value


def finish(e,t,dt=.1,frames=60):
    actions=[];events=[]
    for i in range(frames):
        r=step(e,round(t+i*dt,3),GONE);actions.append(r['action']);events+=r['events']
        if r['action'] in ('death','extraction','uncertain'):break
    return actions,events


class TransitDeadlineTests(unittest.TestCase):
    def test_late_blackout_after_zero_is_transit(self):
        # 2 s after expected zero, no fade ever confirmed (the case build 76 still misses).
        e=engine();last,zero=countdown(e)
        for t in (zero+.5,zero+1.,zero+1.5,zero+2.):step(e,t)   # HUD still shown, badge gone
        actions,events=finish(e,zero+2.1)
        self.assertNotIn('death',actions,actions)
        self.assertIn('transfer_wait',actions)
        loading=[x for x in events if x['event']=='transfer_loading']
        self.assertEqual(loading[0]['evidence']['policy'],'transit_deadline_then_ui_absent')
        self.assertTrue(e.transfer.protected)

    def test_ui_last_seen_025_before_zero_is_transit(self):
        e=engine();last,zero=countdown(e,stop=.9)
        step(e,zero-.25)
        actions,_=finish(e,zero-.15)
        self.assertNotIn('death',actions,actions)
        self.assertIn('transfer_wait',actions)

    def test_ui_last_seen_04_before_zero_is_death(self):
        e=engine();last,zero=countdown(e,stop=.9)
        step(e,zero-.4)
        actions,_=finish(e,zero-.3)
        self.assertEqual(actions[-1],'death',actions)

    def test_ui_gone_after_window_is_death(self):
        e=engine();last,zero=countdown(e)
        t=zero+.1
        while t<zero+2.6:step(e,round(t,3));t+=.1      # HUD kept past the 2.5 s window
        actions,_=finish(e,round(t,3))
        self.assertEqual(actions[-1],'death',actions)

    def test_walk_out_mid_countdown_then_death_is_death(self):
        # Badge vanishes with 4.8 s left (left the zone), killed 2 s later.
        e=engine();t=0.;v=6.
        for _ in range(5):step(e,t,transfer=badge(v));t=round(t+.3,3);v-=.3
        for _ in range(20):step(e,t);t=round(t+.1,3)
        actions,_=finish(e,t)
        self.assertEqual(actions[-1],'death',actions)

    def test_last_reading_above_one_second_gives_no_transit_deadline(self):
        # Badge last read at 1.2 s (walked out in the final seconds), UI lost right at zero.
        e=engine();last,zero=countdown(e,stop=1.2)
        step(e,zero-.1)
        actions,_=finish(e,zero)
        self.assertEqual(actions[-1],'death',actions)

    def test_too_few_decrements_gives_no_transit_deadline(self):
        e=engine()
        step(e,0.,transfer=badge(.8));step(e,.3,transfer=badge(.5))   # 1 decrement only
        step(e,.6)
        actions,_=finish(e,.7)
        self.assertEqual(actions[-1],'death',actions)

    def test_hud_returns_after_transit_resumes(self):
        e=engine();last,zero=countdown(e)
        actions,_=finish(e,zero+.1,frames=10)
        self.assertIn('transfer_wait',actions)
        events=[]
        for i in range(10):events+=step(e,round(zero+3+i*.15,3))['events']
        self.assertIn('transfer_resumed',[x['event'] for x in events])
        self.assertFalse(e.transfer.protected)


if __name__=='__main__':
    unittest.main()
