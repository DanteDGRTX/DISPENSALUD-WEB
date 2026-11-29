// Firebase CLI owns the emulators; test files run serially to avoid port/state races.
import {mkdir} from 'node:fs/promises';
import {spawnSync} from 'node:child_process';
import {resolve} from 'node:path';
import {freePorts} from './course-services.mjs';

if (process.env.GCLOUD_PROJECT !== 'demo-dispensalud-web' ||
    process.env.FIRESTORE_EMULATOR_HOST !== '127.0.0.1:8089' ||
    process.env.FIREBASE_AUTH_EMULATOR_HOST !== '127.0.0.1:9098')
  throw Error('Only the isolated demo-dispensalud-web emulators are allowed.');
await freePorts([8002, 8003, 8005, 8006, 8091, 8092, 5173]);
await mkdir('../build/ci/reports', {recursive: true});
const testEnv={...process.env,NODE_USE_ENV_PROXY:'0',NODE_V8_COVERAGE:resolve('../build/ci/coverage/js/tmp')};
// These clients only use loopback emulators and owned local services. Keep the
// parent's download proxy, but do not tunnel emulator gRPC through that proxy.
for(const key of ['HTTP_PROXY','HTTPS_PROXY','ALL_PROXY','http_proxy','https_proxy','all_proxy','grpc_proxy'])delete testEnv[key];
const result = spawnSync(process.execPath, ['--test', '--test-timeout=300000', '--test-concurrency=1',
  '--test-reporter=spec', '--test-reporter-destination=stdout',
  '--test-reporter=junit', '--test-reporter-destination=../build/ci/reports/integration.xml',
  'tests/firestore.test.mjs', 'tests/design.browser.test.mjs',
  'tests/photos.browser.test.mjs', 'tests/course.browser.test.mjs',
  'tests/inventory.browser.test.mjs', 'tests/devices.browser.test.mjs', 'tests/device-control.browser.test.mjs'], {stdio: 'inherit', windowsHide: true,env:testEnv});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
