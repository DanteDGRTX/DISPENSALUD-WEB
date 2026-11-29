import React, {useId, useState} from 'react';

export const units = {UNIT: 'unidades', BOX: 'cajas', BOTTLE: 'frascos'};
export const stamp = (value) =>
  new Intl.DateTimeFormat('es-PE', {
    dateStyle: 'short',
    timeStyle: 'short',
    timeZone: 'America/Lima',
  }).format(new Date(value));

export function Field({label, children, ...props}) {
  const id = useId();
  return (
    <div className="inventory-field">
      <label htmlFor={id}>{label}</label>
      {children ? React.cloneElement(children, {id}) : <input id={id} {...props} />}
    </div>
  );
}

export function Feedback({error, message, onRetry}) {
  return (
    <>
      {error && (
        <div className="message error" role="alert">
          <p>{error}</p>
          {onRetry && (
            <button className="btn btn-outline-primary" onClick={onRetry}>
              Reintentar carga
            </button>
          )}
        </div>
      )}
      {message && (
        <p className="message success" role="status">
          {message}
        </p>
      )}
    </>
  );
}

export function Summary({counts, loading}) {
  return (
    <div className="inventory-summary" aria-label="Resumen del inventario" aria-busy={loading}>
      {[
        ['products', 'Productos'],
        ['low_stock', 'En mínimo o por debajo'],
        ['suppliers', 'Proveedores'],
        ['movements', 'Movimientos'],
      ].map(([key, label]) => (
        <article className="surface" key={key}>
          <span>{label}</span>
          <strong>{counts?.[key] ?? '—'}</strong>
        </article>
      ))}
    </div>
  );
}

export function Pagination({page, count, onChange, disabled}) {
  return (
    <nav className="inventory-pagination" aria-label="Páginas del inventario">
      <button
        className="btn btn-outline-primary"
        disabled={disabled || page === 1}
        onClick={() => onChange(page - 1)}
      >
        Anterior
      </button>
      <span>
        Página {page} · {count} registros
      </span>
      <button
        className="btn btn-outline-primary"
        disabled={disabled || page * 20 >= count}
        onClick={() => onChange(page + 1)}
      >
        Siguiente
      </button>
    </nav>
  );
}

export function RecordList({tab, rows, selected, onSelect, onEdit, onDelete, onMovement, disabled}) {
  if (!rows.length)
    return (
      <div className="empty">
        <h2>{tab === 'movements' ? 'Sin movimientos registrados' : 'Todavía no hay registros'}</h2>
        <p>
          {tab === 'movements'
            ? 'Selecciona un producto y registra una entrada o salida manual.'
            : 'Crea un registro o cambia la búsqueda.'}
        </p>
      </div>
    );
  return (
    <div className="inventory-records">
      {rows.map((row) =>
        tab === 'items' ? (
          <article
            className={`surface inventory-record ${selected?.id === row.id ? 'inventory-selected' : ''}`}
            key={row.id}
          >
            <div className="inventory-record-heading">
              <div>
                <h3>{row.name}</h3>
                <p>{row.presentation || 'Sin presentación adicional'}</p>
              </div>
              <span className={`tag ${row.low_stock ? 'missed' : 'taken'}`}>
                {row.low_stock ? 'Revisar existencias' : 'Con existencias'}
              </span>
            </div>
            <p className="inventory-balance">
              <strong>{row.balance}</strong> {units[row.unit]} <span>· Mínimo: {row.minimum_stock}</span>
            </p>
            <p className="muted">
              {row.supplier_names.length ? row.supplier_names.join(' · ') : 'Sin proveedores asociados'}
            </p>
            {row.notes && <p className="inventory-notes">{row.notes}</p>}
            <div className="inventory-actions">
              <button className="btn btn-primary" disabled={disabled} onClick={() => onMovement(row)}>
                Registrar movimiento
              </button>
              <button
                className="btn btn-outline-primary"
                disabled={disabled}
                onClick={() => onEdit(row)}
              >
                Editar
              </button>
              <button className="text-button" disabled={disabled} onClick={() => onDelete(row)}>
                Eliminar
              </button>
              <button
                className="text-button"
                aria-pressed={selected?.id === row.id}
                disabled={disabled}
                onClick={() => onSelect(selected?.id === row.id ? null : row)}
              >
                Ver historial
              </button>
            </div>
          </article>
        ) : tab === 'suppliers' ? (
          <article className="surface inventory-record" key={row.id}>
            <h3>{row.name}</h3>
            <p>
              {row.email || 'Sin correo'} · {row.phone || 'Sin teléfono'}
            </p>
            <p>{row.item_count} productos asociados</p>
            {row.notes && <p className="inventory-notes">{row.notes}</p>}
            <div className="inventory-actions">
              <button
                className="btn btn-outline-primary"
                disabled={disabled}
                onClick={() => onEdit(row)}
              >
                Editar
              </button>
              <button className="text-button" disabled={disabled} onClick={() => onDelete(row)}>
                Eliminar
              </button>
            </div>
          </article>
        ) : (
          <article className="surface inventory-record" key={row.id}>
            <div className="inventory-record-heading">
              <h3>{row.item_name}</h3>
              <span className={`tag ${row.kind === 'IN' ? 'taken' : 'late'}`}>
                {row.kind === 'IN' ? 'Entrada' : 'Salida'}
              </span>
            </div>
            <p>
              <strong>
                {row.quantity} {units[row.unit]}
              </strong>{' '}
              · Saldo tras el movimiento: {row.resulting_balance}
            </p>
            <p>{row.reason}</p>
            <small>{stamp(row.created_at)} · Lima</small>
          </article>
        ),
      )}
    </div>
  );
}

export function RecordForm({
  editor,
  suppliers,
  onSubmit,
  onCancel,
  onDirty,
  pending,
  error,
  conflict,
  onReload,
  uncertain,
}) {
  const {kind, row} = editor;
  const movement = kind === 'movement',
    item = kind === 'items';
  const [values, setValues] = useState(() =>
    movement
      ? {kind: 'IN', quantity: '', reason: ''}
      : item
        ? {
            name: row?.name ?? '',
            presentation: row?.presentation ?? '',
            unit: row?.unit ?? 'UNIT',
            minimum_stock: row?.minimum_stock ?? 0,
            notes: row?.notes ?? '',
            suppliers: row?.suppliers ?? [],
          }
        : {
            name: row?.name ?? '',
            email: row?.email ?? '',
            phone: row?.phone ?? '',
            notes: row?.notes ?? '',
          },
  );
  const update = (name, value) => {
    setValues((previous) => ({...previous, [name]: value}));
    onDirty();
  };
  const input = (name, label, props = {}) => (
    <Field
      label={label}
      name={name}
      value={values[name]}
      onChange={(event) => update(name, event.target.value)}
      {...props}
    />
  );
  const submit = (event) => {
    event.preventDefault();
    onSubmit({
      ...values,
      ...(item ? {minimum_stock: Number(values.minimum_stock)} : {}),
      ...(movement ? {quantity: Number(values.quantity)} : {}),
    });
  };
  return (
    <section className="surface inventory-editor" aria-labelledby="inventory-editor-title">
      <h2 id="inventory-editor-title">
        {movement
          ? `Movimiento de ${row.name}`
          : row
            ? 'Editar registro'
            : item
              ? 'Nuevo producto'
              : 'Nuevo proveedor'}
      </h2>
      {movement && (
        <p>
          Saldo consultado:{' '}
          <strong>
            {row.balance} {units[row.unit]}
          </strong>
          . El servidor comprobará las existencias al guardar.
        </p>
      )}
      <form onSubmit={submit}>
        <fieldset disabled={pending || uncertain}>
          {movement ? (
            <>
              <div className="inventory-form-grid">
                <Field label="Tipo de movimiento">
                  <select value={values.kind} onChange={(e) => update('kind', e.target.value)}>
                    <option value="IN">Entrada</option>
                    <option value="OUT">Salida</option>
                  </select>
                </Field>
                {input('quantity', 'Cantidad', {
                  type: 'number',
                  required: true,
                  min: 1,
                  max: 1000000,
                  step: 1,
                })}
              </div>
              {input('reason', 'Motivo del movimiento', {required: true, maxLength: 240})}
              <p className="fine-print">
                Una salida manual de inventario no confirma una toma ni acciona el dispensador. Los
                movimientos se conservan; corrige un error con un movimiento compensatorio.
              </p>
            </>
          ) : (
            <>
              {input('name', item ? 'Nombre del producto' : 'Nombre del proveedor', {
                required: true,
                maxLength: 120,
              })}
              <div className="inventory-form-grid">
                {item ? (
                  <>
                    {input('presentation', 'Presentación', {maxLength: 120})}
                    <Field label="Unidad de conteo">
                      <select
                        value={values.unit}
                        onChange={(e) => update('unit', e.target.value)}
                        disabled={!!row?.has_movements}
                      >
                        {Object.entries(units).map(([key, label]) => (
                          <option value={key} key={key}>
                            {label}
                          </option>
                        ))}
                      </select>
                    </Field>
                    {input('minimum_stock', 'Existencias mínimas', {
                      type: 'number',
                      required: true,
                      min: 0,
                      max: 1000000,
                      step: 1,
                    })}
                  </>
                ) : (
                  <>
                    {input('email', 'Correo del proveedor', {type: 'email', maxLength: 254})}
                    {input('phone', 'Teléfono del proveedor', {type: 'tel', maxLength: 40})}
                  </>
                )}
              </div>
              {item && (
                <fieldset className="inventory-suppliers">
                  <legend>Proveedores asociados</legend>
                  {suppliers.length ? (
                    suppliers.map((supplier) => (
                      <label key={supplier.id}>
                        <input
                          type="checkbox"
                          checked={values.suppliers.includes(supplier.id)}
                          onChange={(e) =>
                            update(
                              'suppliers',
                              e.target.checked
                                ? [...values.suppliers, supplier.id]
                                : values.suppliers.filter((id) => id !== supplier.id),
                            )
                          }
                        />
                        {supplier.name}
                      </label>
                    ))
                  ) : (
                    <p>
                      Crea un proveedor para asociarlo al producto. También puedes guardarlo sin
                      proveedores.
                    </p>
                  )}
                </fieldset>
              )}
              <Field label="Notas">
                <textarea
                  rows="3"
                  maxLength="1000"
                  value={values.notes}
                  onChange={(e) => update('notes', e.target.value)}
                />
              </Field>
              {item && !row && (
                <p className="fine-print">
                  El producto empieza en cero. Registra después una entrada para establecer sus
                  existencias.
                </p>
              )}
            </>
          )}
        </fieldset>
        <Feedback error={error} />
        {conflict && (
          <div className="inventory-conflict">
            <p>
              Tu borrador se conserva. Recarga el registro y revisa los datos actuales antes de editar
              otra vez.
            </p>
            <button type="button" className="btn btn-outline-primary" onClick={onReload}>
              Cargar versión actual
            </button>
          </div>
        )}
        {uncertain && (
          <p role="status">
            No se confirmó el envío. Reintenta sin cambiar los datos para evitar duplicados.
          </p>
        )}
        <div className="inventory-actions">
          <button className="btn btn-primary" type="submit" disabled={pending || conflict}>
            {pending ? 'Confirmando…' : uncertain ? 'Reintentar el mismo envío' : 'Guardar y confirmar'}
          </button>
          <button
            className="btn btn-outline-primary"
            type="button"
            disabled={pending}
            onClick={onCancel}
          >
            Cancelar
          </button>
        </div>
      </form>
    </section>
  );
}
