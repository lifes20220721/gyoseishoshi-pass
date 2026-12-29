"""Sync only the approved Ver.1.4.1 Web files to the old administrative site."""
import argparse
from contextlib import closing, contextmanager
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import secrets
import socket
import ssl
import subprocess

DOMAIN = 'gyoseishoshipass.com'
ENGINE_SHA = '4e1b17f74c02912cf9e26707435281d6189b8ce2'
FILES = frozenset(('app.js', 'styles.css', 'service-worker.js', 'index.html'))
BASELINE_SHA = '4bc55b73aaf9e6ea3b796b947022725cf288daa8'
HERE = Path(__file__).resolve().parent


def digest(body):
    return hashlib.sha256(body).hexdigest()


def git_sha(path):
    return subprocess.check_output(['git', '-C', str(path), 'rev-parse', 'HEAD'], text=True).strip()


def load_engine(path):
    if git_sha(path) != ENGINE_SHA:
        raise ValueError('UNREVIEWED_PLACEMENT_ENGINE')
    spec = importlib.util.spec_from_file_location('placement_engine', path / 'hosting/xs968799/deploy.py')
    engine = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(engine)
    if (engine.HOST, engine.ACCOUNT, engine.IP) != ('sv17319.xserver.jp', 'xs968799', '85.131.200.80'):
        raise ValueError('WRONG_SERVER')
    return engine


def load_payload(source):
    release = json.loads((HERE / 'content-release.json').read_text())
    if set(release['source_files']) != FILES or git_sha(source) != release['source_commit']:
        raise ValueError('UNAPPROVED_CONTENT_SOURCE')
    payload = {}
    for name, expected in release['source_files'].items():
        body = (source / name).read_bytes()
        if digest(body) != expected:
            raise ValueError('SOURCE_HASH_MISMATCH: ' + name)
        payload[name] = body.replace(b'icons/', b'app-icons/') if name.endswith('.html') else body
    return payload, release


def validate_payload(payload):
    if set(payload) != FILES:
        raise ValueError('ONLY_FEEDBACK_WEB_FILES_ALLOWED')


def inspect_state(remote, baseline, payload):
    validate_payload(payload)
    root = PurePosixPath(DOMAIN) / 'public_html'
    if not remote.exists(root, 'dir'):
        raise ValueError('DOMAIN_NOT_CONFIGURED')
    if {'index.php', 'wp-config.php'} & remote.listing(root).keys():
        raise ValueError('EXISTING_DYNAMIC_SITE')
    originals = {}
    for name in sorted(set(baseline) | FILES):
        path = root / name
        body = remote.read(path) if remote.exists(path, 'file') else None
        originals[name] = body
        if name not in FILES:
            if body != baseline[name]:
                raise ValueError('PROTECTED_FILE_DIFFERS_FROM_VERIFIED_BASELINE: ' + name)
        elif name in baseline:
            if body not in (baseline[name], payload[name]):
                raise ValueError('CONTENT_CHANGED_OUTSIDE_APPROVED_RELEASE: ' + name)
        elif body is not None and body != payload[name]:
            raise ValueError('NEW_PAGE_ALREADY_HAS_OTHER_CONTENT: ' + name)
    return originals


def verify_protected(remote, originals):
    protected = {name: body for name, body in originals.items() if name not in FILES}
    for name, body in protected.items():
        if remote.read(PurePosixPath(DOMAIN) / 'public_html' / name) != body:
            raise ValueError('PROTECTED_FILE_CHANGED: ' + name)
    return {'verified_files': len(protected), 'all_bytes_unchanged': True,
            'files': {name: digest(body) for name, body in protected.items()}}


@contextmanager
def one_domain(engine):
    """Narrow the existing engine's domain allowlist for this operation."""
    previous = engine.DOMAINS
    engine.DOMAINS = (DOMAIN,)
    try:
        yield
    finally:
        engine.DOMAINS = previous


def place_content(engine, remote, payload, batch):
    validate_payload(payload)
    with one_domain(engine):
        return engine.place(remote, {DOMAIN: payload}, batch)


class OldHTTPS(http.client.HTTPSConnection):
    def connect(self):
        raw = socket.create_connection(('85.131.200.80', 443), self.timeout)
        try:
            self.sock = self._context.wrap_socket(raw, server_hostname=DOMAIN)
        except Exception:
            raw.close()
            raise


def https_verify(files):
    results = []
    for name, expected in files.items():
        with closing(OldHTTPS(DOMAIN, timeout=30, context=ssl.create_default_context())) as connection:
            connection.request('GET', '/' + name, headers={'Cache-Control': 'no-cache'})
            response = connection.getresponse()
            body = response.read(10 * 1024 * 1024)
            results.append({'file': name, 'status': response.status, 'sha256': digest(body),
                            'sha256_matches': response.status == 200 and body == expected})
    if not all(item['sha256_matches'] for item in results):
        raise ValueError('OLD_SERVER_HTTPS_CONTENT_MISMATCH: ' + json.dumps(results))
    return {'domain': DOMAIN, 'direct_ipv4': '85.131.200.80', 'certificate_verified': True,
            'sni': DOMAIN, 'public_dns_used': False, 'verified_files': len(results), 'files': results}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--action', choices=('inspect', 'update-content'), required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--engine', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--baseline-source', type=Path, required=True)
    args = parser.parse_args()
    payload, release = load_payload(args.source)
    engine = load_engine(args.engine)
    if git_sha(args.baseline_source) != BASELINE_SHA:
        raise ValueError('UNREVIEWED_BASELINE')
    names = set(engine.load_release()[DOMAIN]) | {'guides.css', 'how-to-use.html', 'install.html', 'exam.html', 'study-method.html', 'administrative-law.html', 'civil-law.html', 'related-app-links.js'}
    baseline = engine.icon_compatibility({DOMAIN: {name: (args.baseline_source / name).read_bytes() for name in names}})[0][DOMAIN]
    if len(baseline) != 37:
        raise ValueError('UNEXPECTED_BASELINE')
    if set(socket.gethostbyname_ex(engine.HOST)[2]) != {engine.IP}:
        raise ValueError('OLD_SERVER_IP_CHANGED')
    password = os.environ.get('XSERVER_XS968799_FTP_PASSWORD')
    if not password:
        raise ValueError('OLD_SERVER_SECRET_MISSING')
    report = {'action': args.action, 'server_id': engine.ACCOUNT, 'domain': DOMAIN,
              'source_commit': release['source_commit'], 'engine_commit': ENGINE_SHA,
              'target_files': sorted(FILES), 'dns_changed': False, 'other_sites_written': False,
              'adsense_review_requested': False, 'server_files_written': False}
    try:
        with engine.SessionFTP(context=ssl.create_default_context(), timeout=60) as ftp:
            ftp.connect(engine.HOST, 21)
            ftp.login(engine.ACCOUNT, password)
            ftp.prot_p()
            if ftp.pwd() not in ('/', '/home/xs968799', '/home/xs968799/'):
                raise ValueError('UNEXPECTED_FTP_HOME')
            remote = engine.Remote(ftp)
            originals = inspect_state(remote, baseline, payload)
            report['before'] = {name: digest(body) if body is not None else None
                                for name, body in originals.items()}
            print('PREFLIGHT_OK', len(originals), flush=True)
            if args.action == 'update-content':
                if any(originals[name] != body for name, body in payload.items()):
                    # Reuse verified private backups, staging, index-last rename and rollback.
                    report['placement'] = place_content(engine, remote, payload, secrets.token_hex(10))
                    report['server_files_written'] = True
                report['ftp_verification'] = engine.verify(remote, {DOMAIN: payload})
                report['protected'] = verify_protected(remote, originals)
        # Also check the DirectoryIndex root URL explicitly. Read-only inspection
        # after deployment verifies the installed release without any FTP writes.
        report['https_verification'] = https_verify({**baseline, **payload, '': payload['index.html']})
        report['passed'] = True
    finally:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print('CONTENT_RESULT', json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
