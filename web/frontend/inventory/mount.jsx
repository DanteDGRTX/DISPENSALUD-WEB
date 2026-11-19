import React from 'react';
import {createRoot} from 'react-dom/client';
import {InventoryApp} from './App.jsx';
import {InventoryClient} from './client.js';

export function mountInventory(element, auth, uid) {
  const client = new InventoryClient(auth, uid),
    lifecycle = {dirty: false},
    root = createRoot(element);
  const beforeUnload = (event) => {
    if (lifecycle.dirty) {
      event.preventDefault();
      event.returnValue = '';
    }
  };
  window.addEventListener('beforeunload', beforeUnload);
  root.render(<InventoryApp client={client} lifecycle={lifecycle} />);
  return {
    element,
    canLeave: () =>
      !lifecycle.dirty ||
      window.confirm(
        'Hay un borrador o envío de inventario sin confirmar. ¿Quieres salir sin conservar el formulario?',
      ),
    close() {
      window.removeEventListener('beforeunload', beforeUnload);
      client.close();
      root.unmount();
    },
  };
}
