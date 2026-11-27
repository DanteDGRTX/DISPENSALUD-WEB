// Real React + Django/SQLite + Firebase emulators; all accounts/data are fictitious.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdir} from 'node:fs/promises';
import {resolve} from 'node:path';
import {chromium, expect} from '@playwright/test';
import {initializeApp, deleteApp} from 'firebase/app';
import {
  getAuth,
  connectAuthEmulator,
  createUserWithEmailAndPassword,
  sendEmailVerification,
  applyActionCode,
  reload,
} from 'firebase/auth';
import {getFirestore, connectFirestoreEmulator} from 'firebase/firestore';
import {AccountRepository} from '../frontend/repository.js';
import {freePorts, stopOwned} from '../../scripts/course-services.mjs';
import {pythonExecutable, browserOptions} from '../../scripts/test-platform.mjs';

test(
  'inventory CRUD, retry, concurrency, isolation, persistence and independent React CORS',
  {timeout: 180000},
  async () => {
    assert.equal(process.env.FIRESTORE_EMULATOR_HOST, '127.0.0.1:8089');
    await freePorts([8006, 5173]);
    const base = 'http://localhost:8006',
      projectId = 'demo-dispensalud-web',
      apps = [],
      password = 'Fictitious-inventory-2026';
    const output = resolve('build/inventory-browser', crypto.randomUUID());
    await mkdir(output, {recursive: true});
    const captures = process.env.DISPENSALUD_CAPTURE_DIR;
    if (captures) await mkdir(captures, {recursive: true});
    const account = async () => {
      const app = initializeApp({projectId, apiKey: 'demo-key'}, crypto.randomUUID());
      apps.push(app);
      const auth = getAuth(app);
      connectAuthEmulator(auth, 'http://127.0.0.1:9098', {disableWarnings: true});
      const email = 'inventory-' + crypto.randomUUID() + '@example.test';
      const {user} = await createUserWithEmailAndPassword(auth, email, password);
      await sendEmailVerification(user);
      const inbox = await (
        await fetch(`http://127.0.0.1:9098/emulator/v1/projects/${projectId}/oobCodes`)
      ).json();
      await applyActionCode(auth, inbox.oobCodes.find((code) => code.email === email).oobCode);
      await reload(user);
      const db = getFirestore(app);
      connectFirestoreEmulator(db, '127.0.0.1', 8089);
      return {email, token: await user.getIdToken(true), repo: new AccountRepository(db, user.uid)};
    };
    const python = pythonExecutable(),
      env = {
        ...process.env,
        DJANGO_DEBUG: '1',
        DISPENSALUD_FIREBASE_EMULATORS: '1',
        DISPENSALUD_SPRING_URL: '',
        DJANGO_DATA_DIR: output,
        FIREBASE_WEB_API_KEY: 'demo-key',
      };
    let django,
      frontend,
      browser,
      logs = '';
    const start = async () => {
      django = spawn(python, ['manage.py', 'runserver', '127.0.0.1:8006', '--noreload'], {
        windowsHide: true,
        env,
      });
      django.stdout.on('data', (chunk) => (logs += chunk));
      django.stderr.on('data', (chunk) => (logs += chunk));
      for (let n = 0; n < 100; n++) {
        try {
          if ((await fetch(base + '/salud/')).ok) return;
        } catch {}
        if (django.exitCode !== null) break;
        await new Promise((done) => setTimeout(done, 100));
      }
      throw Error('Django failed to start: ' + logs);
    };
    const request = (token, path, method = 'GET', body, headers = {}) =>
      fetch(base + '/api/inventory/v1/' + path, {
        method,
        headers: {
          Authorization: 'Bearer ' + token,
          ...(body ? {'Content-Type': 'application/json'} : {}),
          ...headers,
        },
        body: body ? JSON.stringify(body) : undefined,
      });
    try {
      const migration = spawn(python, ['manage.py', 'migrate', '--noinput'], {
        env,
        windowsHide: true,
        stdio: 'ignore',
      });
      assert.equal(await new Promise((done) => migration.on('exit', done)), 0);
      await start();
      const a = await account(),
        b = await account();
      assert.equal((await fetch(base + '/api/inventory/v1/items/')).status, 401);
      assert.equal((await request(a.token, 'items/?token=not-a-real-token')).status, 400);
      browser = await chromium.launch(browserOptions());
      const context = await browser.newContext({viewport: {width: 1440, height: 1000}}),
        page = await context.newPage(),
        errors = [];
      page.on('pageerror', (reason) => {
        errors.push(reason.message);
        console.error('Browser error:', reason.message);
      });
      const login = async (mail) => {
        await page.goto(base + '/ingresar/');
        await page.getByLabel('Correo electrónico', {exact: true}).fill(mail);
        await page.getByLabel('Contraseña', {exact: true}).fill(password);
        await page.getByRole('button', {name: 'Entrar a mi espacio →', exact: true}).click();
        await expect(
          page.getByRole('heading', {name: 'Cuidar empieza aquí.', exact: true}),
        ).toBeVisible();
      };
      await login(a.email);
      await page.getByRole('link', {name: 'Inventario', exact: true}).click();
      const module = page.locator('.inventory-module'),
        editor = () => module.locator('.inventory-editor');
      const save = () =>
        editor().getByRole('button', {name: 'Guardar y confirmar', exact: true}).click();
      await expect(module.getByRole('button', {name: '+ Nuevo producto', exact: true})).toBeEnabled();
      await module.getByRole('button', {name: 'Proveedores', exact: true}).click();
      await module.getByRole('button', {name: '+ Nuevo proveedor', exact: true}).click();
      await editor()
        .getByLabel('Nombre del proveedor', {exact: true})
        .fill('FICTICIO · Proveedor de insumos');
      await editor().getByLabel('Correo del proveedor', {exact: true}).fill('supply@example.test');
      await save();
      await expect(editor()).toHaveCount(0);
      await module.getByRole('button', {name: 'Productos', exact: true}).click();
      await module.getByRole('button', {name: '+ Nuevo producto', exact: true}).click();
      await editor()
        .getByLabel('Nombre del producto', {exact: true})
        .fill('FICTICIO · Insumo de demostración');
      await editor().getByLabel('Presentación', {exact: true}).fill('Envase de ejemplo');
      await editor().getByLabel('Existencias mínimas', {exact: true}).fill('4');
      await editor().getByLabel('FICTICIO · Proveedor de insumos', {exact: true}).check();
      await save();
      await expect(editor()).toHaveCount(0);
      const row = () =>
        module
          .locator('.inventory-record')
          .filter({
            has: page.getByRole('heading', {name: 'FICTICIO · Insumo de demostración', exact: true}),
          });
      await expect(row()).toBeVisible();
      let item = (await (await request(a.token, 'items/')).json()).results[0];
      assert.equal(item.balance, 0);
      assert.equal(item.supplier_names.length, 1);
      // The server commits, but the first response is deliberately lost.
      await row().getByRole('button', {name: 'Registrar movimiento', exact: true}).click();
      await editor().getByLabel('Cantidad', {exact: true}).fill('10');
      await editor()
        .getByLabel('Motivo del movimiento', {exact: true})
        .fill('Entrada ficticia para demostrar reintento');
      await page.route(
        '**/api/inventory/v1/movements/',
        async (route) => {
          if (route.request().method() !== 'POST') return route.continue();
          await route.fetch();
          await route.abort('failed');
        },
        {times: 1},
      );
      await save();
      await expect(
        editor().getByRole('button', {name: 'Reintentar el mismo envío', exact: true}),
      ).toBeVisible();
      await expect(editor().getByLabel('Cantidad', {exact: true})).toBeDisabled();
      await editor().getByRole('button', {name: 'Reintentar el mismo envío', exact: true}).click();
      await expect(editor()).toHaveCount(0);
      let movements = await (await request(a.token, 'movements/')).json();
      assert.equal(movements.count, 1);
      item = await (await request(a.token, `items/${item.id}/`)).json();
      assert.equal(item.balance, 10);
      await row().getByRole('button', {name: 'Registrar movimiento', exact: true}).click();
      await editor().getByLabel('Tipo de movimiento', {exact: true}).selectOption('OUT');
      await editor().getByLabel('Cantidad', {exact: true}).fill('11');
      await editor().getByLabel('Motivo del movimiento', {exact: true}).fill('Salida ficticia');
      await save();
      await expect(editor().getByRole('alert')).toContainText('insuficientes');
      await expect(editor().getByLabel('Cantidad', {exact: true})).toHaveValue('11');
      await editor().getByLabel('Cantidad', {exact: true}).fill('3');
      await save();
      await expect(editor()).toHaveCount(0);
      await row().getByRole('button', {name: 'Editar', exact: true}).click();
      await editor().getByLabel('Notas', {exact: true}).fill('Borrador local que debe conservarse');
      item = await (await request(a.token, `items/${item.id}/`)).json();
      assert.equal(
        (
          await request(a.token, `items/${item.id}/`, 'PATCH', {
            notes: 'Otro cliente',
            version: item.version,
          })
        ).status,
        200,
      );
      await save();
      await expect(editor().getByRole('alert')).toContainText('cambió');
      await expect(editor().getByLabel('Notas', {exact: true})).toHaveValue(
        'Borrador local que debe conservarse',
      );
      page.once('dialog', (dialog) => dialog.accept());
      await editor().getByRole('button', {name: 'Cargar versión actual', exact: true}).click();
      await expect(editor().getByLabel('Notas', {exact: true})).toHaveValue('Otro cliente');
      await editor().getByLabel('Notas', {exact: true}).fill('Edición revisada y confirmada');
      await save();
      await expect(editor()).toHaveCount(0);
      await row().getByRole('button', {name: 'Ver historial', exact: true}).click();
      await expect(module.locator('.inventory-record')).toHaveCount(2);
      await module.getByRole('button', {name: 'Productos', exact: true}).click();
      await row().getByRole('button', {name: 'Eliminar', exact: true}).click();
      await module.getByRole('button', {name: 'Confirmar eliminación', exact: true}).click();
      await expect(module.getByRole('alert')).toContainText('movimientos');
      assert.equal((await request(a.token, `items/${item.id}/`)).status, 200);
      await module.getByRole('button', {name: 'Actualizar inventario', exact: true}).click();
      await expect(row()).toBeVisible();
      // Outgoing entries from two simultaneous clients cannot make stock negative.
      const concurrent = await Promise.all([
        request(a.token, 'movements/', 'POST', {
          item: item.id,
          kind: 'OUT',
          quantity: 5,
          reason: 'Concurrencia ficticia A',
          request_id: crypto.randomUUID(),
        }),
        request(a.token, 'movements/', 'POST', {
          item: item.id,
          kind: 'OUT',
          quantity: 5,
          reason: 'Concurrencia ficticia B',
          request_id: crypto.randomUUID(),
        }),
      ]);
      assert.equal(concurrent.filter((response) => response.status === 201).length, 1);
      assert(concurrent.every((response) => [201, 409, 503].includes(response.status)));
      item = await (await request(a.token, `items/${item.id}/`)).json();
      assert.equal(item.balance, 2);
      // A second account cannot see or modify IDs learned from account A.
      assert.equal((await request(b.token, `items/${item.id}/`)).status, 404);
      assert.equal(
        (
          await request(b.token, `items/${item.id}/`, 'PUT', {
            name: 'Intrusión ficticia',
            version: item.version,
          })
        ).status,
        404,
      );
      assert.equal(
        (
          await request(b.token, `items/${item.id}/`, 'DELETE', undefined, {
            'If-Match': `"${item.version}"`,
          })
        ).status,
        404,
      );
      assert.equal((await (await request(b.token, 'items/')).json()).count, 0);
      await page.reload();
      await expect(row()).toBeVisible();
      if (captures)
        await page.screenshot({
          path: resolve(captures, 'inventario-escritorio.png'),
          fullPage: true,
          animations: 'disabled',
        });
      await page.setViewportSize({width: 390, height: 844});
      await expect(row()).toBeVisible();
      assert(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        'Mobile overflow',
      );
      if (captures)
        await page.screenshot({
          path: resolve(captures, 'inventario-movil.png'),
          fullPage: true,
          animations: 'disabled',
        });
      await page.setViewportSize({width: 1440, height: 1000});
      await module.getByRole('button', {name: '+ Nuevo producto', exact: true}).click();
      await editor().getByLabel('Nombre del producto', {exact: true}).fill('FICTICIO · Sin conexión');
      await context.setOffline(true);
      await save();
      await expect(editor().getByRole('alert')).toContainText('conexión');
      await expect(editor().getByLabel('Nombre del producto', {exact: true})).toHaveValue(
        'FICTICIO · Sin conexión',
      );
      await context.setOffline(false);
      page.once('dialog', (dialog) => dialog.accept());
      await editor().getByRole('button', {name: 'Cancelar', exact: true}).click();
      // Add/delete empty resources exercises normal 204 through the React client.
      await module.getByRole('button', {name: '+ Nuevo producto', exact: true}).click();
      await editor().getByLabel('Nombre del producto', {exact: true}).fill('FICTICIO · Temporal');
      await save();
      await expect(editor()).toHaveCount(0);
      const temporary = module
        .locator('.inventory-record')
        .filter({has: page.getByRole('heading', {name: 'FICTICIO · Temporal', exact: true})});
      await temporary.getByRole('button', {name: 'Eliminar', exact: true}).click();
      await module.getByRole('button', {name: 'Confirmar eliminación', exact: true}).click();
      await expect(temporary).toHaveCount(0);
      // Restart the Django process with the same persistent directory.
      await stopOwned(django);
      await start();
      assert.equal((await (await request(a.token, `items/${item.id}/`)).json()).balance, 2);
      // Standalone React comes from 5173 and consumes Django on 8006 with real CORS.
      frontend = spawn(
        process.execPath,
        ['dev/inventory-client.mjs', '--emulators', '--api-port=8006'],
        {windowsHide: true, stdio: 'ignore'},
      );
      for (let n = 0; n < 50; n++) {
        try {
          if ((await fetch('http://localhost:5173/runtime.json')).ok) break;
        } catch {}
        await new Promise((done) => setTimeout(done, 100));
      }
      const standalone = await context.newPage();
      standalone.on('pageerror', (reason) => errors.push(reason.message));
      await standalone.goto('http://localhost:5173/');
      await standalone.getByLabel('Correo electrónico', {exact: true}).fill(a.email);
      await standalone.getByLabel('Contraseña', {exact: true}).fill(password);
      await standalone.getByRole('button', {name: 'Ingresar', exact: true}).click();
      await expect(
        standalone.getByRole('heading', {name: 'FICTICIO · Insumo de demostración', exact: true}),
      ).toBeVisible();
      const cors = await standalone.evaluate(async () => {
        const result = await fetch('http://127.0.0.1:8006/api/inventory/v1/items/');
        return result.status;
      });
      assert.equal(cors, 401, 'CORS permits the client origin without granting identity');
      if (captures)
        await standalone.screenshot({
          path: resolve(captures, 'react-independiente.png'),
          fullPage: true,
          animations: 'disabled',
        });
      // Exercise a real Firebase sign-out rejection from browser session storage.
      // The synthetic fault is local persistence, never a fake service response.
      await standalone.evaluate(() => {
        const original=Storage.prototype.removeItem;
        window.restoreFixtureStorage=()=>{Storage.prototype.removeItem=original;};
        Storage.prototype.removeItem=function(key){
          if(key.startsWith('firebase:authUser:'))throw new DOMException('Controlled fixture storage failure','SecurityError');
          return original.call(this,key);
        };
      });
      await standalone.getByRole('button',{name:'Cerrar sesión',exact:true}).click();
      await expect(standalone.getByRole('alert')).toContainText('No se pudo cerrar sesión');
      await standalone.evaluate(()=>{window.restoreFixtureStorage();delete window.restoreFixtureStorage;});
      await standalone.getByRole('button',{name:'Cerrar sesión',exact:true}).click();
      await expect(standalone.getByRole('heading',{name:'Acceso al inventario',exact:true})).toBeVisible();
      await standalone.close();
      await page.getByRole('button', {name: 'Salir', exact: true}).click();
      await login(b.email);
      await page.getByRole('link', {name: 'Inventario', exact: true}).click();
      await expect(
        module.getByRole('heading', {name: 'Todavía no hay registros', exact: true}),
      ).toBeVisible();
      assert.equal(
        await module.getByText('FICTICIO · Insumo de demostración', {exact: true}).count(),
        0,
      );
      for (let n = 0; n < 21; n++) {
        assert.equal((await request(b.token, 'items/', 'POST', {name: `FICTICIO · Página ${String(n).padStart(2, '0')}`})).status, 201);
      }
      await module.getByRole('button', {name: 'Actualizar inventario', exact: true}).click();
      await module.getByRole('button', {name: 'Siguiente', exact: true}).click();
      await expect(module.locator('.inventory-record')).toHaveCount(1);
      await module.locator('.inventory-record').getByRole('button', {name: 'Eliminar', exact: true}).click();
      await module.getByRole('button', {name: 'Confirmar eliminación', exact: true}).click();
      await expect(module.locator('.inventory-pagination')).toContainText('Página 1 · 20 registros');
      await expect(module.locator('.inventory-record')).toHaveCount(20);
      assert.deepEqual(errors, []);
    } catch (reason) {
      if (browser) {
        for (const context of browser.contexts())
          for (const page of context.pages())
            console.error((await page.locator('body').innerText()).slice(-3500));
      }
      throw reason;
    } finally {
      await browser?.close();
      await stopOwned(frontend);
      await stopOwned(django);
      await Promise.all(apps.map((app) => deleteApp(app)));
    }
  },
);
