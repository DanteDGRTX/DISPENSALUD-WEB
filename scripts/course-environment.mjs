import {randomBytes} from 'node:crypto';
import {resolve} from 'node:path';

// Build one coherent environment for the three local services. Demo mode must
// never inherit production identities or call the prescription provider.
export function courseEnvironment({emulator, management, supervision, output, parent = process.env}) {
  if (emulator && (parent.GCLOUD_PROJECT !== 'demo-dispensalud-web' ||
      parent.FIRESTORE_EMULATOR_HOST !== '127.0.0.1:8089' ||
      parent.FIREBASE_AUTH_EMULATOR_HOST !== '127.0.0.1:9098'))
    throw Error('Inicia ambos emuladores locales con el proyecto demo-dispensalud-web.');
  if (!emulator && (parent.FIRESTORE_EMULATOR_HOST || parent.FIREBASE_AUTH_EMULATOR_HOST))
    throw Error('No combines Firebase real con variables de emuladores heredadas.');
  const project = emulator ? 'demo-dispensalud-web' : 'dispensalud-130f5';
  const env = {...parent, DISPENSALUD_SUPERVISION_TOKEN: randomBytes(48).toString('base64url'),
    DISPENSALUD_SUPERVISION_URL: `http://127.0.0.1:${supervision}`, DISPENSALUD_SUPERVISION_PORT: String(supervision),
    DISPENSALUD_SPRING_PORT: String(management), DISPENSALUD_SPRING_URL: `http://127.0.0.1:${management}`,
    DISPENSALUD_FIREBASE_EMULATORS: emulator ? '1' : '0', FIREBASE_PROJECT_ID: project, GCLOUD_PROJECT: project,
    DJANGO_DEBUG: '1', DJANGO_DATA_DIR: resolve(output, 'data')};
  if (emulator) {
    Object.assign(env, {SPRING_PROFILES_ACTIVE: 'course-emulator', FIREBASE_WEB_API_KEY: 'demo-key',
      DISPENSALUD_DEVICES_ENABLED: '1', DISPENSALUD_AI_ENABLED: '0', DISPENSALUD_AI_LOCAL_CONFIG: '0', GEMINI_API_KEY: ''});
    delete env.GOOGLE_APPLICATION_CREDENTIALS;
  } else if (env.SPRING_PROFILES_ACTIVE === 'course-emulator') delete env.SPRING_PROFILES_ACTIVE;
  return env;
}
