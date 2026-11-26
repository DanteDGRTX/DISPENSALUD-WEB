// Firebase CLI owns the emulators; test files run serially to avoid port/state races.
import {mkdir} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {freePorts} from './course-services.mjs';

if (process.env.GCLOUD_PROJECT !== 'demo-dispensalud-web' ||
    process.env.FIRESTORE_EMULATOR_HOST !== '127.0.0.1:8089' ||
    process.env.FIREBASE_AUTH_EMULATOR_HOST !== '127.0.0.1:9098')
  throw Error('Only the isolated demo-dispensalud-web emulators are allowed.');
await freePorts([8002, 8003, 8005, 8006, 8091, 8092, 5173]);
await mkdir('../build/ci/reports', {recursive: true});
const result = spawnSync(process.execPath, ['--test', '--test-concurrency=1',
  '--test-reporter=spec', '--test-reporter-destination=stdout',
  '--test-reporter=junit', '--test-reporter-destination=../build/ci/reports/integration.xml',
  'tests/firestore.test.mjs', 'tests/design.browser.test.mjs',
  'tests/photos.browser.test.mjs', 'tests/course.browser.test.mjs',
  'tests/inventory.browser.test.mjs', 'tests/devices.browser.test.mjs'], {stdio: 'inherit', windowsHide: true});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
