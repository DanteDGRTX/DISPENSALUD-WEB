// Bounded HTTP read-load acceptance against real DRF/ORM and isolated Auth.
// This measures a local scenario, not production capacity or physical hardware.
import assert from 'node:assert/strict';
import {spawn, execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {createWriteStream} from 'node:fs';
import {mkdir, readFile, writeFile} from 'node:fs/promises';
import {homedir} from 'node:os';
import {resolve} from 'node:path';
import {performance} from 'node:perf_hooks';
import {initializeApp, deleteApp} from 'firebase/app';
import {getAuth, connectAuthEmulator, createUserWithEmailAndPassword,
  sendEmailVerification, applyActionCode, reload} from 'firebase/auth';
import {freePorts, stopOwned} from '../../scripts/course-services.mjs';
import {pythonExecutable} from '../../scripts/test-platform.mjs';

assert.equal(process.env.GCLOUD_PROJECT, 'demo-dispensalud-web');
assert.equal(process.env.FIREBASE_AUTH_EMULATOR_HOST, '127.0.0.1:9098');
assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8089');
const criteria = Object.freeze({users: 10, durationMs: 30000, maxRequestsPerUser: 1000,
  thinkTimeMs: 25, minimumRequests: 200, maxErrors: 0,
  p95Ms: 2000, p99Ms: 5000, crossAccountDisclosures: 0});
const output = resolve(homedir(), '.codex/artifacts/dispensalud-load',
  new Date().toISOString().replaceAll(/[:.]/g, '-'));
await mkdir(output, {recursive: true});
const base = 'http://127.0.0.1:8016', apps = [], samples = [], failures = [];
const log = createWriteStream(resolve(output, 'django.log'));
const env = {...process.env, DJANGO_SETTINGS_MODULE: 'config.settings', DJANGO_DEBUG: '1',
  DJANGO_DATA_DIR: resolve(output, 'data'), DISPENSALUD_FIREBASE_EMULATORS: '1',
  DISPENSALUD_SPRING_URL: '', DISPENSALUD_AI_ENABLED: '0', DISPENSALUD_AI_LOCAL_CONFIG: '0',
  GEMINI_API_KEY: '', FIREBASE_WEB_API_KEY: 'demo-key', PYTHONUTF8: '1'};
env.FIREBASE_PROJECT_ID = 'demo-dispensalud-web';
delete env.GOOGLE_APPLICATION_CREDENTIALS;
let server, started;
const result = {scope: 'local HTTP authenticated inventory read load; not production',
  sourceCommit: execFileSync('git', ['rev-parse', 'HEAD'], {encoding: 'utf8'}).trim(),
  worktreeDirty: Boolean(execFileSync('git', ['status', '--porcelain'], {encoding: 'utf8'}).trim()),
  sourceFiles: Object.fromEntries(await Promise.all(['tests/inventory.load.mjs', 'package.json'].map(async path =>
    [path, createHash('sha256').update(await readFile(path)).digest('hex')]))),
  criteria, output, passed: false};
const request = (token, path, method = 'GET', body) => fetch(base + '/api/inventory/v1/' + path, {
  method, signal: AbortSignal.timeout(10000), headers: {Authorization: 'Bearer ' + token,
    ...(body ? {'Content-Type': 'application/json'} : {})},
  body: body ? JSON.stringify(body) : undefined,
});
const json = async (response, status = 200) => {
  assert.equal(response.status, status, 'Unexpected HTTP status');
  return response.json();
};
const account = async () => {
  const app = initializeApp({projectId: 'demo-dispensalud-web', apiKey: 'demo-key'}, crypto.randomUUID());
  apps.push(app);
  const auth = getAuth(app);
  connectAuthEmulator(auth, 'http://127.0.0.1:9098', {disableWarnings: true});
  const email = 'load-' + crypto.randomUUID() + '@example.test';
  const {user} = await createUserWithEmailAndPassword(auth, email, 'Fictitious-load-only-2026!');
  await sendEmailVerification(user);
  const inbox = await (await fetch('http://127.0.0.1:9098/emulator/v1/projects/demo-dispensalud-web/oobCodes')).json();
  await applyActionCode(auth, inbox.oobCodes.find(code => code.email === email).oobCode);
  await reload(user);
  const token = await user.getIdToken(true);
  const supplier = await json(await request(token, 'suppliers/', 'POST', {name: 'FICTICIO proveedor ' + user.uid}), 201);
  const item = await json(await request(token, 'items/', 'POST', {
    name: 'FICTICIO insumo ' + user.uid, unit: 'UNIT', suppliers: [supplier.id], minimum_stock: 0,
  }), 201);
  const movement = await json(await request(token, 'movements/', 'POST', {
    item: item.id, kind: 'IN', quantity: 5, reason: 'Carga aislada de lectura', request_id: crypto.randomUUID(),
  }), 201);
  return {token, item, supplier, movement};
};
try {
  await freePorts([8016]);
  const python = pythonExecutable();
  execFileSync(python, ['manage.py', 'migrate', '--noinput'], {env, windowsHide: true, stdio: 'ignore'});
  server = spawn(python, ['manage.py', 'runserver', '127.0.0.1:8016', '--noreload'], {env, windowsHide: true});
  server.stdout.pipe(log, {end: false}); server.stderr.pipe(log, {end: false});
  await new Promise((done, reject) => {
    server.once('error', reject);
    (async () => {
      for (let n = 0; n < 100; n++) {
        try {if ((await fetch(base + '/salud/', {signal: AbortSignal.timeout(500)})).ok) return done();} catch {}
        if (server.exitCode !== null) break;
        await new Promise(resolve => setTimeout(resolve, 100));
      }
      reject(Error('Isolated Django failed to start; inspect external django.log.'));
    })().catch(reject);
  });
  assert.equal((await fetch(base + '/api/inventory/v1/items/')).status, 401);
  const users = [];
  // Setup is serial, outside timing; the measured workload is concurrent reads.
  for (let i = 0; i < criteria.users; i++) users.push(await account());
  for (const user of users) await json(await request(user.token, 'overview/'));
  started = performance.now();
  await Promise.all(users.map(async user => {
    for (let i = 0; i < criteria.maxRequestsPerUser && performance.now() - started < criteria.durationMs; i++) {
      const endpoint = ['items/', 'suppliers/', 'movements/', 'overview/'][i % 4];
      const before = performance.now();
      try {
        const body = await json(await request(user.token, endpoint));
        if (endpoint === 'overview/') {
          assert.equal(body.products, 1); assert.equal(body.suppliers, 1); assert.equal(body.movements, 1);
        } else {
          const expected = endpoint === 'items/' ? user.item : endpoint === 'suppliers/' ? user.supplier : user.movement;
          assert.deepEqual(body.results.map(row => row.id), [expected.id], 'Account-scoped rows must match exactly');
        }
      } catch (error) {failures.push({endpoint, message: error.message});}
      finally {samples.push(performance.now() - before);}
      await new Promise(done => setTimeout(done, criteria.thinkTimeMs));
    }
  }));
  const seconds = (performance.now() - started) / 1000;
  samples.sort((a, b) => a - b);
  const percentile = p => Math.round(samples[Math.ceil(samples.length * p) - 1] * 100) / 100;
  result.measurements = {requests: samples.length, errors: failures.length,
    seconds, requestsPerSecond: samples.length / seconds, p50Ms: percentile(0.5),
    p95Ms: percentile(0.95), p99Ms: percentile(0.99)};
  // Negative ownership check and unchanged ledger/balances after the workload.
  assert.equal((await request(users[1].token, 'items/' + users[0].item.id + '/')).status, 404);
  for (const user of users) assert.equal((await json(await request(user.token, 'items/' + user.item.id + '/'))).balance, 5);
  assert.equal((await fetch(base + '/salud/')).status, 200);
  result.isolationAndBalancesPassed = true;
  assert.equal(failures.length, criteria.maxErrors, JSON.stringify(failures.slice(0, 3)));
  assert(samples.length >= criteria.minimumRequests, 'Insufficient workload');
  assert(seconds * 1000 >= criteria.durationMs, 'The sustained workload ended early');
  assert(result.measurements.p95Ms <= criteria.p95Ms, 'p95 exceeds the predefined 2000 ms criterion');
  assert(result.measurements.p99Ms <= criteria.p99Ms, 'p99 exceeds the predefined 5000 ms criterion');
  result.passed = true;
} catch (error) {result.error = error.message; process.exitCode = 1;}
finally {
  await stopOwned(server);
  await Promise.allSettled(apps.map(app => deleteApp(app)));
  await new Promise(done => log.end(done));
  result.failures = failures;
  await writeFile(resolve(output, 'result.json'), JSON.stringify(result, null, 2) + '\n');
  console.log(JSON.stringify(result));
}
