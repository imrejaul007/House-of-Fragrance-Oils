"""Exercise the real poller using temporary local Git repositories only.

The Git wrapper substitutes only the origin identity for a local fixture. Fake
deployment probes never invoke Docker or a database. No network is used.
"""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
GIT=shutil.which('git')

@unittest.skipUnless(GIT and shutil.which('flock') and shutil.which('timeout') and shutil.which('bash'),
                     'Linux Git/flock/timeout/bash required')
class StagingPoller(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/'source'
        self.bare=self.root/'origin.git'
        self.work=self.root/'work'
        self.source.mkdir()
        self.env=dict(os.environ,GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null',
                      PUBLIC_SITE='0',ENABLE_STRIPE_LIVE_CHECKOUT='0',
                      ENABLE_DIRECT_OFFERS='0',ENABLE_BUNDLE_OFFERS='0',
                      HOUSE_AUTO_STAGING='0')
        self.git(self.source,'init','-b','main')
        self.git(self.source,'config','user.name','CI Fixture')
        self.git(self.source,'config','user.email','ci@example.invalid')
        (self.source/'scripts').mkdir()
        shutil.copy(ROOT/'scripts/poll-staging.sh',self.source/'scripts/poll-staging.sh')
        (self.source/'.gitignore').write_text('.env\n.staging-deploy.lock\n.database-provision.lock\n')
        (self.source/'deployment_checks.py').write_text(
            'import os,subprocess,sys\n'
            'assert sys.argv[1]=="--expected-revision"\n'
            'assert subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()==sys.argv[2]\n'
            'raise SystemExit(1 if os.getenv("FAIL_VERIFY")=="1" else 0)\n')
        (self.source/'scripts/deploy-staging.sh').write_text(
            '#!/usr/bin/env bash\nset -euo pipefail\n'
            '[[ "$1" == --staging-lock-held ]]\n'
            '[[ /proc/$$/fd/8 -ef .staging-deploy.lock ]]\n'
            'flock -n 8\n'
            '[[ /proc/$$/fd/9 -ef .database-provision.lock ]]\n'
            'flock -n 9\n'
            'git rev-parse HEAD >> .git/deployed-fixture\n'
            '[[ "${FAIL_DEPLOY:-0}" == 0 ]]\n')
        (self.source/'version').write_text('first\n')
        self.git(self.source,'add','.')
        self.git(self.source,'commit','-m','initial')
        self.git(self.root,'clone','--bare',str(self.source),str(self.bare))
        self.git(self.root,'clone',str(self.bare),str(self.work))
        (self.work/'.env').write_text('FIXTURE=1\n')
        self.initial=self.git(self.work,'rev-parse','HEAD')
        self.git(self.source,'remote','add','origin',str(self.bare))
        binary=self.root/'bin'
        binary.mkdir()
        wrapper=binary/'git'
        # Substitute the canonical origin URL only; real local Git handles every
        # status, fetch, revision, ancestry and merge operation.
        wrapper.write_text('#!/usr/bin/env bash\n'
            'if [[ "$*" == "remote get-url origin" ]]; then\n'
            '  printf "%s\\n" "${FIXTURE_ORIGIN:-https://github.com/imrejaul007/House-of-Fragrance-Oils.git}"\n'
            'else\n'
            '  exec '+repr(GIT)+' "$@"\n'
            'fi\n')
        wrapper.chmod(0o700)
        self.env['PATH']=str(binary)+os.pathsep+self.env['PATH']

    def git(self,cwd,*args):
        return subprocess.run([GIT,*args],cwd=cwd,env=self.env,text=True,
                              capture_output=True,check=True).stdout.strip()

    def advance(self):
        (self.source/'version').write_text('candidate\n')
        self.git(self.source,'add','version')
        self.git(self.source,'commit','-m','candidate')
        self.git(self.source,'push','origin','main')
        return self.git(self.source,'rev-parse','HEAD')

    def poll(self,mode,*extra):
        env=dict(self.env,**dict(extra))
        return subprocess.run(['bash','scripts/poll-staging.sh',mode],cwd=self.work,
            env=env,text=True,capture_output=True,timeout=20)

    def test_check_and_fast_forward(self):
        target=self.advance()
        check=self.poll('--check')
        self.assertEqual(check.returncode,0,check.stderr)
        self.assertIn(target,check.stdout)
        self.assertEqual(self.git(self.work,'rev-parse','HEAD'),self.initial)
        self.assertNotEqual(self.poll('--apply').returncode,0)
        result=self.poll('--apply',('HOUSE_AUTO_STAGING','1'))
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('STAGING_POLL_DEPLOYED_AND_VERIFIED',result.stdout)
        self.assertEqual(self.git(self.work,'rev-parse','HEAD'),target)
        self.assertEqual((self.work/'.git/deployed-fixture').read_text().splitlines(),[target])
        self.assertFalse((self.work/'.git/house-staging-poller.blocked').exists())
        self.assertIn('STAGING_CURRENT',self.poll('--apply',('HOUSE_AUTO_STAGING','1')).stdout)
        self.assertEqual((self.work/'.git/deployed-fixture').read_text().splitlines(),[target])

    def test_failed_deploy_blocks_retries(self):
        target=self.advance()
        result=self.poll('--apply',('HOUSE_AUTO_STAGING','1'),('FAIL_DEPLOY','1'))
        self.assertNotEqual(result.returncode,0)
        marker=self.work/'.git/house-staging-poller.blocked'
        self.assertIn(target,marker.read_text())
        self.assertNotEqual(self.poll('--apply',('HOUSE_AUTO_STAGING','1')).returncode,0)
        self.assertEqual((self.work/'.git/deployed-fixture').read_text().splitlines(),[target])

    def test_rejects_dirty_wrong_origin_and_unverified(self):
        self.advance()
        (self.work/'version').write_text('dirty')
        self.assertNotEqual(self.poll('--apply',('HOUSE_AUTO_STAGING','1')).returncode,0)
        self.git(self.work,'restore','version')
        self.assertNotEqual(self.poll('--check',('FIXTURE_ORIGIN','https://example.invalid/other.git')).returncode,0)
        self.assertNotEqual(self.poll('--apply',('HOUSE_AUTO_STAGING','1'),('FAIL_VERIFY','1')).returncode,0)
        self.assertNotEqual(self.poll('--apply',('HOUSE_AUTO_STAGING','1'),('PUBLIC_SITE','1')).returncode,0)
        self.assertEqual(self.git(self.work,'rev-parse','HEAD'),self.initial)
        self.assertFalse((self.work/'.git/deployed-fixture').exists())

    def test_database_lock_blocks_checkout_change(self):
        self.advance()
        import fcntl
        with (self.work/'.database-provision.lock').open('w') as fd:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            result=self.poll('--apply',('HOUSE_AUTO_STAGING','1'))
            self.assertNotEqual(result.returncode,0)
            self.assertIn('database operation',result.stderr)
        self.assertEqual(self.git(self.work,'rev-parse','HEAD'),self.initial)
        self.assertFalse((self.work/'.git/house-staging-poller.blocked').exists())

    def test_refuses_remote_rewind(self):
        target=self.advance()
        self.assertEqual(self.poll('--apply',('HOUSE_AUTO_STAGING','1')).returncode,0)
        self.git(self.source,'reset','--hard',self.initial)
        self.git(self.source,'push','--force','origin','main')
        result=self.poll('--apply',('HOUSE_AUTO_STAGING','1'))
        self.assertNotEqual(result.returncode,0)
        self.assertIn('not a fast-forward',result.stderr)
        self.assertEqual(self.git(self.work,'rev-parse','HEAD'),target)
