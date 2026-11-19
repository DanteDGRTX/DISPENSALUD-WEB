import {test} from 'node:test';
import assert from 'node:assert/strict';
import {InventoryClient} from '../frontend/inventory/client.js';

test('inventory sends bearer only in headers, JSON/version and safe search', async (t) => {
  const auth = {currentUser: {uid: 'a', getIdToken: async () => 'fictitious-token'}},
    client = new InventoryClient(auth, 'a');
  const requests = [];
  t.mock.method(globalThis, 'fetch', async (url, options) => {
    requests.push({url, options});
    return new Response(JSON.stringify({results: [], next: null}), {status: 200});
  });
  await client.list('items', {search: 'Caja * / á'});
  assert(requests[0].url.includes('search=Caja+*+%2F+%C3%A1'));
  assert(!requests[0].url.includes('fictitious-token'));
  assert.equal(requests[0].options.headers.Authorization, 'Bearer fictitious-token');
  assert.equal(requests[0].options.credentials, 'omit');
  await client.request('items/00000000-0000-4000-a000-000000000001/', {method: 'DELETE', version: 3});
  assert.equal(requests[1].options.headers['If-Match'], '"3"');
  for (const path of [
    'https://foreign.example/items/',
    '../photos/',
    'items/?token=bad',
    'items/#token',
  ])
    await assert.rejects(client.request(path), /Ruta/);
  client.close();
});

test('a token resolved after account switch is not sent', async (t) => {
  let resolveToken;
  const auth = {currentUser: {uid: 'a', getIdToken: () => new Promise((done) => (resolveToken = done))}};
  const client = new InventoryClient(auth, 'a');
  let calls = 0;
  t.mock.method(globalThis, 'fetch', async () => {
    calls++;
  });
  const pending = client.request('overview/');
  auth.currentUser = {uid: 'b'};
  resolveToken('fictitious-token');
  await assert.rejects(pending, /cuenta cambió/);
  assert.equal(calls, 0);
  client.close();
});

test('old-account response cannot reach a new session and errors remain actionable', async (t) => {
  const auth = {currentUser: {uid: 'a', getIdToken: async () => 'fictitious-token'}},
    client = new InventoryClient(auth, 'a');
  t.mock.method(globalThis, 'fetch', async () => {
    auth.currentUser = {uid: 'b'};
    return new Response('{"private":true}', {status: 200});
  });
  await assert.rejects(client.request('overview/'), /cuenta cambió/);
  client.close();
  auth.currentUser = {uid: 'a', getIdToken: async () => 'fictitious-token'};
  const active = new InventoryClient(auth, 'a');
  globalThis.fetch = async () => new Response('{"quantity":["Cantidad no válida."]}', {status: 400});
  await assert.rejects(
    active.request('movements/', {method: 'POST', body: {}}),
    (error) => error.status === 400 && error.message.includes('Cantidad'),
  );
  globalThis.fetch = async () => {
    throw new TypeError('network');
  };
  await assert.rejects(
    active.request('items/'),
    (error) => error.status === 0 && error.message.includes('borrador'),
  );
  active.close();
});
