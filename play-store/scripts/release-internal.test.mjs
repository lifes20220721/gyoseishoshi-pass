import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import test from 'node:test';
import { releaseInternal } from './release-internal.mjs';

const bundle = Buffer.from('fake-unit-test-bundle');
const expectedSha256 = createHash('sha256').update(bundle).digest('hex');
const track = (name, code) => ({ track: name, releases: [{ name: ({2:'1.1.0',3:'1.1.1',4:'1.1.2',5:'1.1.3'})[code], status: 'completed', versionCodes: [String(code)] }] });
function fixture({ badUpload = false, changeClosed = false, failUpload = false, existingCode = 4 } = {}) {
  const calls = [];
  let tracks = [track('internal', 4), track('alpha', 4), { track: 'production', releases: [] }];
  const request = async options => {
    calls.push(options);
    const { method, url } = options;
    if (method === 'POST' && url.endsWith('/edits')) return { data: { id: calls.length === 1 ? 'first' : 'readback' } };
    if (method === 'GET' && url.endsWith('/tracks')) return { data: { tracks: structuredClone(tracks) } };
    if (method === 'GET' && url.endsWith('/bundles')) return { data: { bundles: [{ versionCode: existingCode }] } };
    if (method === 'POST' && url.endsWith('bundles?uploadType=media')) {
      if (failUpload) throw new Error('UPLOAD_FAILED');
      return { data: { versionCode: badUpload ? 6 : 5, sha256: expectedSha256 } };
    }
    if (method === 'PUT') {
      assert(url.endsWith('/tracks/internal'));
      tracks[0] = structuredClone(options.data);
      if (changeClosed) tracks[1] = track('alpha', 5);
    }
    return { data: {} };
  };
  return { calls, request };
}

test('publish updates internal only, validates, commits and reads back all tracks', async () => {
  const f = fixture();
  const result = await releaseInternal({ ...f, publish: true, bundle, expectedSha256 });
  assert.equal(result.published, true);
  assert.equal(result.nonInternalTracksUnchanged, true);
  assert.deepEqual(f.calls.filter(c => c.method === 'PUT').map(c => c.url.split('/tracks/')[1]), ['internal']);
  assert(f.calls.find(c => c.url.endsWith(':validate')));
  assert(f.calls.find(c => c.url.endsWith(':commit')));
  assert(f.calls.at(-1).url.endsWith('/edits/readback'));
});
test('inspection does not upload, update tracks, validate or commit', async () => {
  const f = fixture();
  const result = await releaseInternal(f);
  assert.equal(result.published, false);
  assert(!f.calls.some(c => c.method === 'PUT' || c.url.includes('/upload/') || c.url.endsWith(':commit')));
  assert.equal(f.calls.at(-1).method, 'DELETE');
});
for (const scenario of [{ badUpload: true }, { changeClosed: true }, { failUpload: true }, { existingCode: 5 }]) {
  test(`unsafe state ${JSON.stringify(scenario)} never commits and cleans edit`, async () => {
    const f = fixture(scenario);
    await assert.rejects(releaseInternal({ ...f, publish: true, bundle, expectedSha256 }));
    assert(!f.calls.some(c => c.url.endsWith(':commit')));
    assert.equal(f.calls.at(-1).method, 'DELETE');
  });
}
test('invalid local bundle is rejected before any API call', async () => {
  const f = fixture();
  await assert.rejects(releaseInternal({ ...f, publish: true, bundle, expectedSha256: 'incorrect' }));
  assert.equal(f.calls.length, 0);
});
