export class InventoryError extends Error {
  constructor(message, status = 0) {
    super(message);
    this.status = status;
  }
}

const fieldLabels = {
  name: 'Nombre', email: 'Correo', phone: 'Teléfono', suppliers: 'Proveedores',
  minimum_stock: 'Existencias mínimas', quantity: 'Cantidad', reason: 'Motivo',
  item: 'Producto', version: 'Versión', detail: 'Detalle', non_field_errors: 'Registro',
};

function describe(value) {
  if (Array.isArray(value)) return value.map(describe).join(' ');
  if (value && typeof value === 'object')
    return Object.entries(value)
      .map(
        ([key, detail]) =>
          `${fieldLabels[key] ?? key}: ${describe(detail)}`,
      )
      .join(' ');
  return String(value ?? '');
}

export class InventoryClient {
  constructor(auth, uid, {base = '/api/inventory/v1/'} = {}) {
    this.auth = auth;
    this.uid = uid;
    this.base = base;
    this.controllers = new Set();
    this.closed = false;
  }
  check() {
    if (this.closed || this.auth.currentUser?.uid !== this.uid)
      throw new InventoryError('La cuenta cambió. Vuelve a ingresar.', 401);
  }
  async request(path, {method = 'GET', body, version, signal} = {}) {
    const target = new URL(path, 'https://inventory.invalid/');
    if (
      target.origin !== 'https://inventory.invalid' ||
      target.hash ||
      !/^\/(?:overview|items|suppliers|movements)\/(?:[0-9a-f-]{36}\/)?$/.test(target.pathname) ||
      [...target.searchParams.keys()].some(
        (key) => !['page', 'page_size', 'search', 'item'].includes(key),
      )
    )
      throw new InventoryError('Ruta de inventario no válida.');
    this.check();
    const controller = new AbortController();
    this.controllers.add(controller);
    const abort = () => controller.abort();
    signal?.addEventListener('abort', abort, {once: true});
    if (signal?.aborted) controller.abort();
    const timeout = setTimeout(abort, 15000);
    try {
      const token = await this.auth.currentUser.getIdToken();
      this.check();
      const headers = {Authorization: `Bearer ${token}`};
      if (body !== undefined) headers['Content-Type'] = 'application/json';
      if (version !== undefined) headers['If-Match'] = `"${version}"`;
      const response = await fetch(this.base + path, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        credentials: 'omit',
        cache: 'no-store',
        redirect: 'error',
        signal: controller.signal,
      });
      this.check();
      const data = response.status === 204 ? null : await response.json();
      this.check();
      if (!response.ok) throw new InventoryError(describe(data), response.status);
      return data;
    } catch (error) {
      if (error instanceof InventoryError) throw error;
      if (controller.signal.aborted && signal?.aborted)
        throw new DOMException('Cancelado', 'AbortError');
      throw new InventoryError(
        'No se pudo confirmar la conexión. Tu borrador se conserva; reintenta con los mismos datos.',
      );
    } finally {
      clearTimeout(timeout);
      signal?.removeEventListener('abort', abort);
      this.controllers.delete(controller);
    }
  }
  list(resource, {page = 1, search = '', item = ''} = {}, signal) {
    const query = new URLSearchParams({page: String(page)});
    if (search) query.set('search', search);
    if (item) query.set('item', item);
    return this.request(`${resource}/?${query}`, {signal});
  }
  async supplierOptions(signal) {
    // Bounded page traversal; the server caps each account at 200 suppliers.
    let page = 1,
      rows = [];
    while (page <= 4) {
      const data = await this.request(`suppliers/?page=${page}&page_size=50`, {signal});
      rows.push(...data.results);
      if (!data.next) return rows;
      page++;
    }
    return rows;
  }
  close() {
    this.closed = true;
    for (const controller of this.controllers) controller.abort();
    this.controllers.clear();
  }
}
