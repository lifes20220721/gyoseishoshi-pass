import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(os.environ['PLACEMENT_ENGINE_DIR']) / 'hosting/xs968799'))
import deploy
from test_deploy import MemoryFTP
import content_update as update

class FeedbackPlacementTests(unittest.TestCase):
    def fixture(self, fail=None):
        ftp=MemoryFTP(fail)
        baseline={'index.html':b'old administrative','app.js':b'learning','styles.css':b'old style','service-worker.js':b'old cache','subscription.js':b'billing','privacy.html':b'privacy','exam.html':b'exam guide'}
        for name,body in baseline.items(): ftp.files['gyoseishoshipass.com/public_html/'+name]=body
        return ftp,baseline,{'index.html':b'new home','app.js':b'new feedback behavior','styles.css':b'new margin','service-worker.js':b'new cache version'}

    def test_only_link_files_change_with_private_backup(self):
        ftp,baseline,payload=self.fixture()
        before=ftp.files.copy()
        originals=update.inspect_state(deploy.Remote(ftp),baseline,payload)
        update.place_content(deploy,deploy.Remote(ftp),payload,'footertest')
        self.assertTrue(update.verify_protected(deploy.Remote(ftp),originals)['all_bytes_unchanged'])
        for name,body in before.items():
            if name.removeprefix('gyoseishoshipass.com/public_html/') not in update.FILES:self.assertEqual(ftp.files[name],body)
        self.assertEqual(ftp.files['.pass-placement/footertest/backup/gyoseishoshipass.com/index.html'],baseline['index.html'])

    def test_failed_rename_restores_existing_index(self):
        ftp,baseline,payload=self.fixture('gyoseishoshipass.com/public_html/index.html')
        before=ftp.files.copy()
        with self.assertRaisesRegex(RuntimeError,'PLACEMENT_FAILED_ROLLED_BACK'):
            update.place_content(deploy,deploy.Remote(ftp),payload,'footertest')
        self.assertEqual({n:b for n,b in ftp.files.items() if not n.startswith('.pass-placement/')},before)

    def test_unexpected_remote_change_stops_before_write(self):
        for name in ['index.html','app.js','subscription.js','privacy.html','exam.html']:
            ftp,baseline,payload=self.fixture()
            ftp.files['gyoseishoshipass.com/public_html/'+name]=b'changed by another writer'
            with self.assertRaises(ValueError):update.inspect_state(deploy.Remote(ftp),baseline,payload)
            self.assertEqual(ftp.operations,[])

    def test_cannot_write_any_other_target(self):
        ftp,baseline,payload=self.fixture()
        for name in ['.htaccess','../index.html','related-app-links.js','subscription-config.js']:
            with self.assertRaisesRegex(ValueError,'ONLY_FEEDBACK_WEB_FILES_ALLOWED'):
                update.place_content(deploy,deploy.Remote(ftp),{**payload,name:b'not allowed'},'footertest')
        self.assertEqual(ftp.operations,[])

if __name__=='__main__':unittest.main()
