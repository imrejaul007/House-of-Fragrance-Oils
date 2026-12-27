import unittest
from staging_poller_units import render, SERVICE, TIMER


class StagingPollerUnits(unittest.TestCase):
    def test_dedicated_minimal_units(self):
        units=render("/srv/house-fragrance-oils","house-deploy")
        self.assertEqual(set(units),(set((SERVICE,TIMER))))
        self.assertIn("User=house-deploy",units[SERVICE])
        self.assertIn("WorkingDirectory=/srv/house-fragrance-oils",units[SERVICE])
        self.assertIn("ExecStart=/usr/bin/bash /srv/house-fragrance-oils/scripts/poll-staging.sh --apply",units[SERVICE])
        self.assertNotIn("PUBLIC_SITE=1",units[SERVICE])
        self.assertIn("Persistent=true",units[TIMER])
        self.assertIn("OnCalendar=*:0/5",units[TIMER])

    def test_reject_injection_and_unreviewed_path(self):
        for root in ("relative","/srv/foo bar","/srv/foo%h","/srv/../other","/srv/foo\nUser=root","/srv/root/"):
            with self.subTest(root=root),self.assertRaises(ValueError):
                render(root,"house-deploy")
        for account in ("bad user","house\nUser=root","--arg","root%h"):
            with self.subTest(account=account),self.assertRaises(ValueError):
                render("/srv/house-fragrance-oils",account)
