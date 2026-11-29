import React, {useEffect, useRef, useState} from 'react';
import {Feedback, Pagination, RecordForm, RecordList, Summary, units} from './components.jsx';

export function InventoryApp({client, lifecycle}) {
  // Shared selection lives here: the list, movement form and history receive
  // the same product through props and report changes through callbacks.
  const [tab, setTab] = useState('items'),
    [query, setQuery] = useState(''),
    [search, setSearch] = useState(''),
    [page, setPage] = useState(1);
  const [selected, setSelected] = useState(null),
    [editor, setEditor] = useState(null),
    [revision, setRevision] = useState(0);
  const [result, setResult] = useState({results: [], count: 0}),
    [counts, setCounts] = useState(null),
    [suppliers, setSuppliers] = useState([]);
  const [loading, setLoading] = useState(true),
    [error, setError] = useState(''),
    [actionError, setActionError] = useState(''),
    [message, setMessage] = useState('');
  const [pending, setPending] = useState(false),
    [formError, setFormError] = useState(''),
    [conflict, setConflict] = useState(false),
    [uncertain, setUncertain] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(null);
  const viewKey = JSON.stringify([tab, page, search, selected?.id]);
  const showLoading = loading || result.key !== viewKey;
  const alive = useRef(true),
    requestKey = useRef(null),
    inFlight = useRef(false);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      lifecycle.dirty = false;
    };
  }, [lifecycle]);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(query);
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [query]);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    Promise.all([
      client.list(tab, {page, search, item: tab === 'movements' ? selected?.id : ''}, controller.signal),
      client.request('overview/', {signal: controller.signal}),
      client.supplierOptions(controller.signal),
    ])
      .then(([rows, summary, options]) => {
        if (!controller.signal.aborted) {
          setResult({...rows, key: viewKey});
          setCounts(summary);
          setSuppliers(options);
        }
      })
      .catch((reason) => {
        if (!controller.signal.aborted) {
          // Deleting the last record of a page can invalidate that page. Keep
          // navigation usable when another client removes records as well.
          if (reason.status === 404 && page > 1) setPage(page - 1);
          else setError(reason.message);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [client, tab, page, search, selected?.id, revision]);
  const abandon = () =>
    !lifecycle.dirty ||
    window.confirm(
      'Hay un borrador o un envío sin confirmar. ¿Quieres salir sin conservar este formulario?',
    );
  const clearEditor = () => {
    setEditor(null);
    setFormError('');
    setConflict(false);
    setUncertain(false);
    requestKey.current = null;
    lifecycle.dirty = false;
  };
  const open = (kind, row = null) => {
    if (pending || !abandon()) return;
    clearEditor();
    setMessage('');
    setActionError('');
    setEditor({kind, row, key: crypto.randomUUID()});
    requestKey.current = crypto.randomUUID();
    queueMicrotask(() =>
      document
        .querySelector('#inventory-editor-title')
        ?.scrollIntoView({block: 'nearest', behavior: 'smooth'}),
    );
  };
  const switchTab = (next) => {
    if (pending || !abandon()) return;
    clearEditor();
    setConfirmDelete(null);
    setTab(next);
    setPage(1);
    setQuery('');
    setSearch('');
    setError('');
    setActionError('');
  };
  const refresh = () => setRevision((value) => value + 1);
  const saved = (text) => {
    if (!alive.current) return;
    clearEditor();
    setMessage(text);
    setError('');
    setActionError('');
    refresh();
  };
  const save = async (values) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setPending(true);
    setFormError('');
    lifecycle.dirty = true;
    try {
      const {kind, row} = editor;
      if (kind === 'movement') {
        await client.request('movements/', {
          method: 'POST',
          body: {...values, item: row.id, request_id: requestKey.current},
        });
        if (alive.current) {
          setSelected(null);
          saved('Movimiento confirmado. Las existencias y su historial se guardaron juntos.');
        }
      } else {
        const payload = {...values, ...(row ? {version: row.version} : {})};
        await client.request(`${kind}/${row ? row.id + '/' : ''}`, {
          method: row ? 'PUT' : 'POST',
          body: payload,
        });
        if (alive.current) {
          setSelected(null);
          saved('Registro confirmado por el servidor.');
        }
      }
    } catch (reason) {
      if (alive.current) {
        setFormError(reason.message);
        setConflict(!!editor.row && editor.kind !== 'movement' && reason.status === 409);
        setUncertain(editor.kind === 'movement' && reason.status === 0);
      }
    } finally {
      inFlight.current = false;
      if (alive.current) setPending(false);
    }
  };
  const reloadRecord = async () => {
    if (!window.confirm('Se sustituirá el borrador por la versión actual del servidor. ¿Continuar?'))
      return;
    setPending(true);
    try {
      const row = await client.request(`${editor.kind}/${editor.row.id}/`);
      if (alive.current) {
        setEditor({...editor, row, key: crypto.randomUUID()});
        setConflict(false);
        setFormError('');
        lifecycle.dirty = false;
      }
    } catch (reason) {
      if (alive.current) setFormError(reason.message);
    } finally {
      if (alive.current) setPending(false);
    }
  };
  const remove = async () => {
    if (inFlight.current) return;
    inFlight.current = true;
    setPending(true);
    setActionError('');
    try {
      await client.request(`${tab}/${confirmDelete.id}/`, {
        method: 'DELETE',
        version: confirmDelete.version,
      });
      if (alive.current) {
        setConfirmDelete(null);
        setSelected(null);
        saved('Registro eliminado.');
      }
    } catch (reason) {
      if (alive.current) {
        setActionError(reason.message);
        if (reason.status === 409) {
          setConfirmDelete(null);
          refresh();
        }
      }
    } finally {
      inFlight.current = false;
      if (alive.current) setPending(false);
    }
  };
  const selectHistory = (row) => {
    if (!abandon()) return;
    clearEditor();
    setSelected(row);
    if (row) {
      setTab('movements');
      setQuery('');
      setSearch('');
      setPage(1);
    }
  };
  return (
    <div className="inventory-module">
      <div className="page-heading">
        <div>
          <p className="eyebrow">ORGANIZACIÓN DE INSUMOS</p>
          <h1>Inventario manual</h1>
          <p>Productos, proveedores y movimientos de tu cuenta.</p>
        </div>
        <button
          className="btn btn-outline-primary"
          onClick={() => {
            setActionError('');
            refresh();
          }}
          disabled={loading || pending}
        >
          Actualizar inventario
        </button>
      </div>
      <p className="inventory-disclaimer">
        Este inventario es manual. Sus movimientos no confirman dispensación, toma ni conexión con el
        equipo.
      </p>
      <Summary counts={counts} loading={showLoading} />
      <div className="inventory-toolbar">
        <div className="inventory-tabs" role="group" aria-label="Sección de inventario">
          {[
            ['items', 'Productos'],
            ['suppliers', 'Proveedores'],
            ['movements', 'Movimientos'],
          ].map(([key, label]) => (
            <button
              key={key}
              className={`btn ${tab === key ? 'btn-primary' : 'btn-outline-primary'}`}
              aria-pressed={tab === key}
              disabled={pending}
              onClick={() => switchTab(key)}
            >
              {label}
            </button>
          ))}
        </div>
        {tab !== 'movements' && (
          <button
            className="btn btn-primary"
            disabled={pending || loading || !!error}
            onClick={() => open(tab)}
          >
            + {tab === 'items' ? 'Nuevo producto' : 'Nuevo proveedor'}
          </button>
        )}
      </div>
      <Feedback error={error || actionError} message={message} onRetry={error ? refresh : null} />
      {confirmDelete && (
        <section className="surface inventory-confirm" aria-labelledby="inventory-delete-title">
          <h2 id="inventory-delete-title">¿Eliminar {confirmDelete.name}?</h2>
          <p>
            Esta acción requiere que el registro no tenga relaciones o movimientos que deban conservarse.
          </p>
          <div className="inventory-actions">
            <button className="btn btn-primary" disabled={pending} onClick={remove}>
              {pending ? 'Eliminando…' : 'Confirmar eliminación'}
            </button>
            <button
              className="btn btn-outline-primary"
              disabled={pending}
              onClick={() => setConfirmDelete(null)}
            >
              Cancelar eliminación
            </button>
          </div>
        </section>
      )}
      {editor && (
        <RecordForm
          key={editor.key}
          editor={editor}
          suppliers={suppliers}
          onSubmit={save}
          onCancel={() => {
            if (abandon()) clearEditor();
          }}
          onDirty={() => {
            lifecycle.dirty = true;
          }}
          pending={pending}
          error={formError}
          conflict={conflict}
          onReload={reloadRecord}
          uncertain={uncertain}
        />
      )}
      {selected && tab === 'movements' && (
        <div className="inventory-filter">
          <p>
            Historial de <strong>{selected.name}</strong> · Último saldo consultado: {selected.balance}{' '}
            {units[selected.unit]}
          </p>
          <button className="text-button" disabled={pending} onClick={() => setSelected(null)}>
            Mostrar todos los productos
          </button>
        </div>
      )}
      <label className="inventory-search">
        Buscar {tab === 'items' ? 'producto' : tab === 'suppliers' ? 'proveedor' : 'movimiento'}
        <input
          type="search"
          value={query}
          maxLength="120"
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Escribe para filtrar"
        />
      </label>
      <div aria-busy={showLoading}>
        {error ? (
          <p>No se pudieron actualizar los registros. Reintenta la carga.</p>
        ) : showLoading ? (
          <p role="status">Cargando inventario…</p>
        ) : (
          <>
            <RecordList
              tab={tab}
              rows={result.results}
              selected={selected}
              onSelect={selectHistory}
              onEdit={(row) => open(tab, row)}
              onDelete={(row) => {
                if (abandon()) {
                  clearEditor();
                  setConfirmDelete(row);
                  setMessage('');
                }
              }}
              onMovement={(row) => open('movement', row)}
              disabled={pending}
            />
            {tab === 'items' && result.results.length > 0 && (
              <p className="fine-print">
                Selecciona «Ver historial» en un producto para consultar sus movimientos.
              </p>
            )}
            <Pagination
              page={page}
              count={result.count}
              onChange={(next) => {
                if (abandon()) {
                  clearEditor();
                  setPage(next);
                }
              }}
              disabled={pending}
            />
          </>
        )}
      </div>
    </div>
  );
}
