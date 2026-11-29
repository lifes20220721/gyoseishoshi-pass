import os
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(os.environ['PLACEMENT_ENGINE_DIR']) / 'hosting/xs968799'))
import deploy
from test_deploy import MemoryFTP
import content_update as update


class ContentUpdateTests(unittest.TestCase):
    def fixture(self, fail=None):
        ftp = MemoryFTP(fail)
        baseline = {'index.html': b'old administrative', 'sitemap.xml': b'old sitemap',
                    'app.js': b'unchanged learning', 'subscription.js': b'unchanged purchases',
                    'privacy.html': b'unchanged privacy'}
        for name, body in baseline.items():
            ftp.files['gyoseishoshipass.com/public_html/' + name] = body
        payload = {name: ('new ' + name).encode() for name in update.FILES}
        return ftp, baseline, payload

    def test_success_only_updates_nine_files_and_keeps_backups(self):
        ftp, baseline, payload = self.fixture()
        before = ftp.files.copy()
        originals = update.inspect_state(deploy.Remote(ftp), baseline, payload)
        update.place_content(deploy, deploy.Remote(ftp), payload, 'contenttest')
        self.assertTrue(update.verify_protected(deploy.Remote(ftp), originals)['all_bytes_unchanged'])
        for name, data in payload.items():
            self.assertEqual(ftp.files['gyoseishoshipass.com/public_html/' + name], data)
        for name, data in before.items():
            if name.removeprefix('gyoseishoshipass.com/public_html/') not in update.FILES:
                self.assertEqual(ftp.files[name], data)
        for name in ['index.html', 'sitemap.xml']:
            self.assertEqual(ftp.files['.pass-placement/contenttest/backup/gyoseishoshipass.com/' + name], baseline[name])
        live = [op[2] for op in ftp.operations if op[0] == 'rename' and '/public_html/' in op[2]]
        self.assertEqual(live[-1], 'gyoseishoshipass.com/public_html/index.html')
        self.assertEqual(deploy.DOMAINS, ('gyoseishoshipass.com', 'shihoshoshipass.com'))

    def test_failure_rolls_back_old_files_and_new_live_pages(self):
        ftp, baseline, payload = self.fixture('gyoseishoshipass.com/public_html/index.html')
        before = ftp.files.copy()
        update.inspect_state(deploy.Remote(ftp), baseline, payload)
        with self.assertRaisesRegex(RuntimeError, 'PLACEMENT_FAILED_ROLLED_BACK'):
            update.place_content(deploy, deploy.Remote(ftp), payload, 'contenttest')
        self.assertEqual({n: b for n, b in ftp.files.items() if not n.startswith('.pass-placement/')}, before)
        self.assertEqual(deploy.DOMAINS, ('gyoseishoshipass.com', 'shihoshoshipass.com'))

    def test_conflicting_new_page_blocks_all_writes(self):
        ftp, baseline, payload = self.fixture()
        ftp.files['gyoseishoshipass.com/public_html/exam.html'] = b'other user content'
        with self.assertRaisesRegex(ValueError, 'NEW_PAGE_ALREADY_HAS_OTHER_CONTENT'):
            update.inspect_state(deploy.Remote(ftp), baseline, payload)
        self.assertEqual(ftp.operations, [])

    def test_changed_learning_purchase_or_privacy_blocks_all_writes(self):
        for name in ['app.js', 'subscription.js', 'privacy.html']:
            with self.subTest(name=name):
                ftp, baseline, payload = self.fixture()
                ftp.files['gyoseishoshipass.com/public_html/' + name] = b'unexpected content'
                with self.assertRaisesRegex(ValueError, 'PROTECTED_FILE_DIFFERS'):
                    update.inspect_state(deploy.Remote(ftp), baseline, payload)
                self.assertEqual(ftp.operations, [])

    def test_other_files_and_traversal_cannot_be_payloads(self):
        for name in ['.htaccess', '../app.js', 'service-worker.js', 'subscription-config.js']:
            ftp, baseline, payload = self.fixture()
            payload[name] = b'not allowed'
            with self.assertRaisesRegex(ValueError, 'ONLY_NINE_APPROVED'):
                update.place_content(deploy, deploy.Remote(ftp), payload, 'contenttest')
            self.assertEqual(ftp.operations, [])

    def test_inspection_is_read_only_and_accepts_already_applied_release(self):
        ftp, baseline, payload = self.fixture()
        for name, body in payload.items():
            ftp.files['gyoseishoshipass.com/public_html/' + name] = body
        originals = update.inspect_state(deploy.Remote(ftp), baseline, payload)
        self.assertTrue(all(originals[name] == body for name, body in payload.items()))
        self.assertEqual(ftp.operations, [])

    def test_pinned_source_and_icon_adaptation(self):
        payload, release = update.load_payload(Path(os.environ['CONTENT_SOURCE_DIR']))
        self.assertEqual(set(payload), update.FILES)
        self.assertIn(b'app-icons/app-icon.svg', payload['index.html'])
        self.assertNotIn(b'"icons/', payload['index.html'])
        self.assertIn(b'aboutPass', payload['index.html'])


if __name__ == '__main__':
    unittest.main()
