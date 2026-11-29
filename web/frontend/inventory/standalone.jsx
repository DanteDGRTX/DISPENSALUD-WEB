import React, {useEffect, useMemo, useState} from 'react';
import {createRoot} from 'react-dom/client';
import {initializeApp} from 'firebase/app';
import {
  initializeAuth,
  browserSessionPersistence,
  connectAuthEmulator,
  onAuthStateChanged,
  signInWithEmailAndPassword,
  signOut,
} from 'firebase/auth';
import {InventoryClient} from './client.js';
import {InventoryApp} from './App.jsx';

// An independently served React SPA, restricted to the local demonstration.
// The integrated production screen uses the existing main.js Firebase session.
const runtime = await (await fetch('/runtime.json')).json();
if (runtime.emulators !== true || !/^http:\/\/127\.0\.0\.1:\d+$/.test(runtime.apiOrigin))
  throw Error('Configuración local no válida.');
const app = initializeApp(
  {projectId: 'demo-dispensalud-web', apiKey: 'demo-key', authDomain: 'localhost'},
  'inventory-standalone',
);
const auth = initializeAuth(app, {persistence: browserSessionPersistence});
connectAuthEmulator(auth, 'http://127.0.0.1:9098', {disableWarnings: true});

function AccountInventory({user}) {
  const [logoutError,setLogoutError] = useState('');
  const client = useMemo(
    () => new InventoryClient(auth, user.uid, {base: runtime.apiOrigin + '/api/inventory/v1/'}),
    [user.uid],
  );
  const lifecycle = useMemo(() => ({dirty: false}), [user.uid]);
  useEffect(() => {
    const guard = (event) => {
      if (lifecycle.dirty) {
        event.preventDefault();
        event.returnValue = '';
      }
    };
    window.addEventListener('beforeunload', guard);
    return () => {
      client.close();
      window.removeEventListener('beforeunload', guard);
    };
  }, [client, lifecycle]);
  return (
    <>
      <div className="inventory-standalone-account">
        <span>{user.email}</span>
        {logoutError && <p role="alert">{logoutError}</p>}
        <button
          className="btn btn-outline-primary"
          onClick={() => {
            if (!lifecycle.dirty || confirm('Hay un borrador sin confirmar. ¿Cerrar sesión?'))
              signOut(auth).catch(()=>setLogoutError('No se pudo cerrar sesión. Reintenta.'));
          }}
        >
          Cerrar sesión
        </button>
      </div>
      <InventoryApp client={client} lifecycle={lifecycle} />
    </>
  );
}

function Standalone() {
  const [user, setUser] = useState(undefined),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  useEffect(() => onAuthStateChanged(auth, setUser), []);
  const login = async (event) => {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError('');
    const values = new FormData(event.currentTarget);
    try {
      await signInWithEmailAndPassword(auth, values.get('email'), values.get('password'));
    } catch {
      setError('No se pudo iniciar sesión. Revisa tus datos y la conexión al emulador local.');
    } finally {
      setBusy(false);
    }
  };
  if (user === undefined) return <p role="status">Comprobando sesión…</p>;
  if (user?.emailVerified) return <AccountInventory key={user.uid} user={user} />;
  return (
    <section className="surface inventory-standalone-login">
      <h1>Acceso al inventario</h1>
      <p>
        Usa una cuenta ficticia verificada del emulador local. La web principal conserva su acceso
        habitual.
      </p>
      {user ? (
        <>
          <p role="alert">Esta cuenta necesita verificar el correo en el acceso principal.</p>
          <button className="btn btn-primary" onClick={() => signOut(auth).catch(()=>setError('No se pudo cerrar sesión. Reintenta.'))}>
            Cerrar sesión
          </button>
        </>
      ) : (
        <form onSubmit={login}>
          <label className="inventory-field">
            Correo electrónico
            <input name="email" type="email" autoComplete="email" required />
          </label>
          <label className="inventory-field">
            Contraseña
            <input name="password" type="password" autoComplete="current-password" required />
          </label>
          <button type="submit" className="btn btn-primary" disabled={busy}>
            {busy ? 'Ingresando…' : 'Ingresar'}
          </button>
        </form>
      )}
      {error && <p className="message error" role="alert">{error}</p>}
    </section>
  );
}

createRoot(document.querySelector('#inventory-app')).render(<Standalone />);
