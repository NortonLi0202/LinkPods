import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('lab', Path(__file__).resolve().parents[1]/'rootless_lab.py')
lab = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lab)


class LabResults(unittest.TestCase):
    good = dict(profileMs='327', routeMs='676', pcmFrames='975', targetRoute='true',
                afterIdle='0', finalProfile='2')

    def test_media_requires_route_release_restore(self):
        self.assertEqual(lab.assess('media',self.good),'route-and-release')
        for key,bad in [('targetRoute','false'), ('pcmFrames','0'), ('routeMs','2001'),
                        ('afterIdle','2'), ('finalProfile','0')]:
            self.assertNotEqual(lab.assess('media',dict(self.good,**{key:bad})),'route-and-release')

    def test_unknown_never_implies_success(self):
        self.assertEqual(lab.assess('remote',self.good),'tone-route-unconfirmed')
        self.assertEqual(lab.assess('remote',{}),'profile-timeout')
        self.assertEqual(lab.assess('media',{'failure':'busy'}),'probe-error')
        self.assertEqual(lab.assess('profile',{'connect':'returned true'}),'request-only')

    def test_existing_link_is_not_a_reconnect(self):
        warm = dict(before='2', afterIdle='2', finalProfile='2', targetRoute='true', toneRoute='true')
        self.assertEqual(lab.assess('remote',warm),'existing-link-retained')
        self.assertEqual(lab.assess('remote',dict(warm, toneRoute='false')),'existing-route-unconfirmed')
        self.assertEqual(lab.assess('remote',dict(warm, finalProfile='0')),'existing-link-changed')
