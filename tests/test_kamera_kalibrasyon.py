"""Otomatik kalibrasyonun donanımdan bağımsız akış kontrolleri."""
import unittest
from kamera_kalibrasyon import AutoCalibration, valid_profile

POSES = {
    'open': [170,170,170,170,170,1.2,.8],
    'fist': [80,80,80,80,90,.3,.3],
    'thumb': [170,170,170,170,90,1,.8],
    'pinch': [130,170,170,170,120,.1,.8],
    'select': [170,80,80,80,90,1,.8],
    'scroll': [170,170,80,80,90,1,.3],
}

class AutoCalibrationTests(unittest.TestCase):
    def test_both_hands_advance_without_capture_at_different_fps(self):
        for fps in (10,30,60):
            session = AutoCalibration(('Right','Left'),0)
            now = 0
            while not session.done and now < 60:
                row = list(POSES[session.steps[session.index][1]])
                if session.hand == 'Left':
                    row[:5] = [v-3 for v in row[:5]]
                session.update(row,now)
                now += 1/fps
            self.assertTrue(session.done)
            self.assertTrue(all(valid_profile(p) for p in session.result.values()))
            self.assertNotEqual(session.result['Right']['close'],session.result['Left']['close'])
            self.assertAlmostEqual(session.result['Left']['two_finger_gap'],.5)

    def test_wrong_pose_and_lost_hand_do_not_advance(self):
        session = AutoCalibration(('Right',),0)
        for i in range(100):
            session.update(POSES['fist'],2+i/30)
        self.assertEqual(session.index,0)
        for i in range(20):
            session.update(POSES['open'],6+i/30)
        session.update(None,7)
        self.assertEqual(session.rows,[])
        session.update(POSES['open'],8)
        self.assertEqual(session.index,0)
        self.assertEqual(len(session.rows),1)

    def test_unstable_pose_does_not_advance(self):
        session = AutoCalibration(('Right',),0)
        for i in range(90):
            row = list(POSES['open'])
            row[0] = 146 if i%2 else 179
            session.update(row,2+i/30)
        self.assertEqual(session.index,0)
        self.assertFalse(session.result)

    def test_missing_frames_do_not_count_as_stable_time(self):
        session = AutoCalibration(('Left',),0)
        for i in range(30):
            session.update(POSES['open'],2+i*.5)
        self.assertEqual(session.index,0)

class GesturePriorityTests(unittest.TestCase):
    def test_stop_latches_through_release_and_tracking_loss(self):
        from kamera_jestleri import GesturePriority
        p = GesturePriority()
        self.assertEqual(p.update([False]*4,[False,False,False,True],False,1),(True,False))
        self.assertEqual(p.update([True]*4,[False]*4,True,1.2),(True,False))
        self.assertEqual(p.update(None,None,False,1.3),(True,False))
        self.assertEqual(p.update([True]*4,[True]*4,False,1.4),(False,False))

    def test_selection_copy_is_not_stop_and_transition_is_not_selection(self):
        from kamera_jestleri import GesturePriority
        p = GesturePriority()
        self.assertEqual(p.update([True,False,False,False],[False]*4,True,1),(False,False))
        self.assertEqual(p.update([True,False,False,False],[False]*4,True,1.13),(False,True))
        self.assertEqual(p.update([True]*4,[False]*4,False,1.2),(False,False))

    def test_cancelled_fist_does_not_fire_on_release(self):
        from kamera_jestleri import ExtraGestures
        e = ExtraGestures()
        self.assertIsNone(e.left(True,False,1))
        self.assertIsNone(e.left(None,False,1.5))
        self.assertIsNone(e.left(False,False,1.7))
        self.assertIsNone(e.left(True,False,2))
        self.assertEqual(e.left(True,False,2.61),'desktop')

if __name__ == '__main__':
    unittest.main()


class LeftClickTests(unittest.TestCase):
    def test_click_hold_release_and_second_click(self):
        from kamera_jestleri import SelectionButton
        b=SelectionButton()
        self.assertFalse(b.update(True,.6,.3,False)[1])
        self.assertTrue(b.update(True,.2,.3,False)[1])
        for _ in range(30): self.assertFalse(b.update(True,.2,.3,False)[1])
        b.update(True,.6,.3,False)
        self.assertTrue(b.update(True,.2,.3,False)[1])
    def test_pose_gate_does_not_erase_observed_open_pinch(self):
        from kamera_jestleri import SelectionButton
        b=SelectionButton()
        b.update(False,.6,.3,False)
        self.assertTrue(b.update(True,.2,.3,False)[1])
    def test_resize_does_not_turn_into_click_while_still_closed(self):
        from kamera_jestleri import SelectionButton
        b=SelectionButton()
        b.update(True,.6,.3,False)
        self.assertFalse(b.update(False,.2,.3,False)[1])
        self.assertFalse(b.update(True,.2,.3,False)[1])


class ScrollAndProfileTests(unittest.TestCase):
    def test_small_motion_accumulates_full_wheel_notches_and_locks_axis(self):
        from kamera_jestleri import ExtraGestures
        g=ExtraGestures();events=[]
        for i in range(21):
            event=g.swipe((.4,.4+i*.005),1+i*.05)
            if event: events.append(event)
        self.assertTrue(events)
        self.assertTrue(all(kind=='scroll' and value%120==0 and value>0 for kind,value in events))
        event=g.swipe((.8,.51),2.05)
        self.assertTrue(event is None or event[0]=='scroll')
    def test_missing_hand_never_adds_jump(self):
        from kamera_jestleri import ExtraGestures
        g=ExtraGestures();g.swipe((.4,.4),1);g.swipe((.4,.43),1.1)
        g.swipe(None,1.15)
        self.assertIsNone(g.swipe((.4,.8),1.2))
    def test_horizontal_motion_still_changes_tabs(self):
        from kamera_jestleri import ExtraGestures
        g=ExtraGestures();g.swipe((.3,.4),1)
        self.assertEqual(g.swipe((.4,.405),1.1),('tab',1))
    def test_relaxed_scroll_pose_updates_thresholds_and_survives_reload(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import kamera_kalibrasyon as calibration
        from kamera_jestleri import two_finger_pose
        session=AutoCalibration(('Left',),0);now=0
        while not session.done and now<30:
            pose=session.steps[session.index][1]
            row=list(POSES[pose])
            if pose=='scroll':row=[140,145,120,120,90,1,.9]
            session.update(row,now);now+=.05
        self.assertTrue(session.done)
        profile=session.result['Left']
        state=calibration.StableHand(profile).update([140,145,120,120,90],0)
        self.assertEqual(state[:4],[True,True,False,False])
        self.assertTrue(two_finger_pose(state[:4],.9,profile))
        profiles={'Right':dict(calibration.DEFAULT),'Left':profile}
        with tempfile.TemporaryDirectory() as directory, patch.object(calibration,'PROFILE',Path(directory)/'profile.json'):
            self.assertTrue(calibration.save_profiles(profiles))
            self.assertEqual(calibration.load_profiles(),profiles)
            profiles['Left']=dict(calibration.DEFAULT)
            self.assertTrue(calibration.save_profiles(profiles))
            self.assertTrue(calibration.restore_profiles())
            self.assertEqual(calibration.load_profiles()['Left'],profile)
