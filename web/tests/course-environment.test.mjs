import {test} from 'node:test';
import assert from 'node:assert/strict';
import {courseEnvironment} from '../../scripts/course-environment.mjs';

const local = {GCLOUD_PROJECT: 'demo-dispensalud-web', FIRESTORE_EMULATOR_HOST: '127.0.0.1:8089',
  FIREBASE_AUTH_EMULATOR_HOST: '127.0.0.1:9098'};
const build = (emulator, parent) => courseEnvironment({emulator, parent, management: 8091,
  supervision: 8092, output: 'build/fictitious-course'});

test('complete demo enables device API and removes inherited external credentials', () => {
  const parent = {...local, GOOGLE_APPLICATION_CREDENTIALS: 'unused-private-file',
    GEMINI_API_KEY: 'unused-test-value', DISPENSALUD_AI_ENABLED: '1', DISPENSALUD_AI_LOCAL_CONFIG: '1'};
  const env = build(true, parent);
  assert.equal(env.DISPENSALUD_DEVICES_ENABLED, '1');
  assert.equal(env.FIREBASE_PROJECT_ID, 'demo-dispensalud-web');
  assert.equal(env.SPRING_PROFILES_ACTIVE, 'course-emulator');
  assert.equal(env.GOOGLE_APPLICATION_CREDENTIALS, undefined);
  assert.equal(env.GEMINI_API_KEY, '');
  assert.equal(env.DISPENSALUD_AI_ENABLED, '0');
  assert.equal(env.DISPENSALUD_AI_LOCAL_CONFIG, '0');
  assert.equal(parent.GOOGLE_APPLICATION_CREDENTIALS, 'unused-private-file');
});

test('demo refuses partial emulators foreign projects and remote emulator addresses', () => {
  for (const parent of [{...local, GCLOUD_PROJECT: 'dispensalud-130f5'},
    {...local, FIREBASE_AUTH_EMULATOR_HOST: undefined}, {...local, FIRESTORE_EMULATOR_HOST: 'remote:8089'}])
    assert.throws(() => build(true, parent), /ambos emuladores/);
});

test('real mode requires explicit device configuration and rejects inherited emulator hosts', () => {
  for (const key of ['FIRESTORE_EMULATOR_HOST', 'FIREBASE_AUTH_EMULATOR_HOST'])
    assert.throws(() => build(false, {[key]: '127.0.0.1:8089'}), /No combines/);
  const env = build(false, {SPRING_PROFILES_ACTIVE: 'course-emulator'});
  assert.equal(env.DISPENSALUD_DEVICES_ENABLED, undefined);
  assert.equal(env.SPRING_PROFILES_ACTIVE, undefined);
  const enabled = build(false, {DISPENSALUD_DEVICES_ENABLED: '1', GOOGLE_APPLICATION_CREDENTIALS: 'private-outside-project'});
  assert.equal(enabled.GOOGLE_APPLICATION_CREDENTIALS, 'private-outside-project');
  assert.equal(enabled.DISPENSALUD_DEVICES_ENABLED, '1');
});
