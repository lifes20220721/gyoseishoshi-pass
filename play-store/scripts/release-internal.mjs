import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash } from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';

const projectDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const root = 'https://androidpublisher.googleapis.com/androidpublisher/v3/applications/com.gyoseishoshipass.app';
const sha256 = bytes => createHash('sha256').update(bytes).digest('hex');
const canonical = value => JSON.stringify(sort(value));
function sort(value) {
  if (Array.isArray(value)) return value.map(sort);
  if (value && typeof value === 'object') return Object.fromEntries(Object.keys(value).sort().map(key => [key, sort(value[key])]));
  return value;
}
const otherTracks = tracks => tracks.filter(track => track.track !== 'internal').sort((a, b) => a.track.localeCompare(b.track));
const internal = tracks => tracks.find(track => track.track === 'internal');
const isRelease = (track, code) => track?.releases?.length === 1 && track.releases[0].status === 'completed'
  && canonical(track.releases[0].versionCodes?.map(String)) === canonical([String(code)]);

export async function releaseInternal({ request, bundle, expectedSha256, publish = false }) {
  if (publish && (!bundle || sha256(bundle) !== expectedSha256)) throw new Error('LOCAL_BUNDLE_HASH_MISMATCH');
  let editUrl, committed = false;
  const report = { packageName: 'com.gyoseishoshipass.app', versionName: '1.1.2', versionCode: 4,
    targetTrack: 'internal', productionOrClosedUpdated: false, published: false };
  try {
    const { data: edit } = await request({ method: 'POST', url: root + '/edits', data: {} });
    if (!edit.id) throw new Error('NO_EDIT_ID');
    editUrl = root + '/edits/' + encodeURIComponent(edit.id);
    const { data: before } = await request({ method: 'GET', url: editUrl + '/tracks' });
    const { data: bundles } = await request({ method: 'GET', url: editUrl + '/bundles' });
    report.tracksBefore = before.tracks || [];
    report.registeredVersionCodes = (bundles.bundles || []).map(item => Number(item.versionCode));
    if (!publish) return report;
    if (!isRelease(internal(report.tracksBefore), 3)) throw new Error('UNEXPECTED_EXISTING_INTERNAL_RELEASE');
    if (report.registeredVersionCodes.some(code => code >= 4)) throw new Error('VERSION_4_ALREADY_REGISTERED_RECHECK_REQUIRED');
    const { data: uploaded } = await request({ method: 'POST',
      url: 'https://androidpublisher.googleapis.com/upload/androidpublisher/v3/applications/com.gyoseishoshipass.app/edits/' + encodeURIComponent(edit.id) + '/bundles?uploadType=media',
      headers: { 'content-type': 'application/octet-stream' }, data: bundle });
    if (Number(uploaded.versionCode) !== 4 || uploaded.sha256?.toLowerCase() !== expectedSha256) throw new Error('UPLOADED_BUNDLE_MISMATCH');
    await request({ method: 'PUT', url: editUrl + '/tracks/internal', data: {
      track: 'internal', releases: [{ name: '1.1.2', versionCodes: ['4'], status: 'completed',
        releaseNotes: [{ language: 'ja-JP', text: '「司法書士PASSへ」だけをPlayストアアプリで直接開き、ストアがない場合は通常のリンクで開くようにしました。' }] }]
    } });
    const { data: pending } = await request({ method: 'GET', url: editUrl + '/tracks' });
    if (canonical(otherTracks(report.tracksBefore)) !== canonical(otherTracks(pending.tracks || []))) throw new Error('NON_INTERNAL_TRACK_CHANGED');
    if (!isRelease(internal(pending.tracks || []), 4)) throw new Error('INTERNAL_RELEASE_NOT_READY');
    await request({ method: 'POST', url: editUrl + ':validate', data: {} });
    await request({ method: 'POST', url: editUrl + ':commit', data: {} });
    committed = true;
    report.published = true;
    report.bundleSha256 = expectedSha256;
    // Read back the committed release in a separate edit; do not commit that edit.
    const { data: check } = await request({ method: 'POST', url: root + '/edits', data: {} });
    const checkUrl = root + '/edits/' + encodeURIComponent(check.id);
    try {
      const { data: after } = await request({ method: 'GET', url: checkUrl + '/tracks' });
      report.tracksAfter = after.tracks || [];
      if (!isRelease(internal(report.tracksAfter), 4)) throw new Error('COMMITTED_INTERNAL_RELEASE_NOT_FOUND');
      if (canonical(otherTracks(report.tracksBefore)) !== canonical(otherTracks(report.tracksAfter))) throw new Error('NON_INTERNAL_TRACK_CHANGED_AFTER_COMMIT');
      report.nonInternalTracksUnchanged = true;
    } finally {
      await request({ method: 'DELETE', url: checkUrl });
    }
    return report;
  } finally {
    if (editUrl && !committed) await request({ method: 'DELETE', url: editUrl });
  }
}

async function main() {
  const mode = process.argv[2];
  if (!['--inspect', '--publish-internal'].includes(mode) || process.argv.length !== 3) throw new Error('INVALID_ACTION');
  const manifest = JSON.parse(await fs.readFile(path.join(projectDir, 'twa-manifest.json'), 'utf8'));
  if (manifest.packageId !== 'com.gyoseishoshipass.app' || manifest.appVersionCode !== 4 || manifest.appVersionName !== '1.1.2') throw new Error('UNEXPECTED_VERSION');
  const credentials = JSON.parse(process.env.PLAY_SERVICE_ACCOUNT_JSON || '{}');
  if (credentials.client_email !== 'gyosei-play-uploader@shihoshoshi-pass-ci.iam.gserviceaccount.com') throw new Error('WRONG_ACCOUNT');
  const { GoogleAuth } = await import('google-auth-library');
  const client = await new GoogleAuth({ credentials, scopes: ['https://www.googleapis.com/auth/androidpublisher'] }).getClient();
  const publish = mode === '--publish-internal';
  const envelope = publish ? JSON.parse(await fs.readFile(path.join(projectDir, '../.github/play-bundles/v4.sealed.json'), 'utf8')) : null;
  const report = await releaseInternal({ request: options => client.request({ ...options, timeout: 60000 }), publish,
    bundle: publish ? await fs.readFile(path.join(projectDir, 'app-release-bundle.aab')) : undefined,
    expectedSha256: envelope?.sha256 });
  await fs.writeFile(path.join(projectDir, 'internal-release-report.json'), JSON.stringify(report, null, 2) + '\n');
  console.log(JSON.stringify(report));
}

if (process.argv[1] && import.meta.url === pathToFileURL(path.resolve(process.argv[1])).href) {
  main().catch(error => { console.error('INTERNAL_RELEASE_STOPPED', error.response?.status || '',
    String(error.response?.data?.error?.message || error.message).slice(0, 1000)); process.exitCode = 1; });
}
