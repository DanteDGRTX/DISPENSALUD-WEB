// Device data is separate from manually confirmed doseEvents.
import {dateInput,epochDay} from './contract.js';
import {mountDeviceControl} from './device-control.js';
import {devicePicture} from './device-picture.js';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function mountDevices(root,user) {
  root.dataset.uid=user.uid;
  let current=null, busy=false, dirty=false,alive=true,control=null,controlId='';
  const requests=new Set();
  const uid=user.uid;
  async function api(path='',method='GET',body) {
    if(!alive||user.uid!==uid || !root.isConnected)throw Error('La sesión cambió.');
    const token=await user.getIdToken();
    if(!alive)throw Error('La sesión cambió.');
    const controller=new AbortController();requests.add(controller);
    const timeout=setTimeout(()=>controller.abort(),12000);
    try{
    const r=await fetch('/api/devices/v1/'+path,{method,credentials:'omit',cache:'no-store',
      signal:controller.signal,
      headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},
      body:body?JSON.stringify(body):undefined});
    let data;
    try{data=await r.json();}catch{throw Error('El servicio del pastillero aún no está disponible. Reintenta más tarde.');}
    if(!r.ok)throw Error(data.error??'No se pudo conectar con el equipo.');
    if(!alive||!root.isConnected)throw Error('La pantalla cambió.');
    return data;
    }finally{clearTimeout(timeout);requests.delete(controller);}
  }
  function message(text) {const el=root.querySelector('[role=status]');if(el)el.textContent=text;}
  function secrets(data) {
    // Never persisted in localStorage, URLs or logs. Hide when the user leaves the page.
    const area=root.querySelector('#device-secret');area.hidden=false;
    area.textContent='Guarda en privado para configurar el ESP32. ID: '+data.id+' · Clave: '+data.secret;
  }
  async function load(id) {current=await api(id+'/');draw();}
  function draw() {
    if(!alive)return;
    const preserved=controlId===current?.id?control:null;
    if(control&&!preserved){control.close();control=null;}
    const d=current, edit=d&&d.role!=='viewer';
    root.innerHTML=`<h1>Mi pastillero</h1><p>Cuatro casillas con recordatorios, sensores de acceso y botones para silenciar.</p>
      <p>El retiro es manual. La batería alimenta el equipo; su porcentaje no se mide. Un acceso no confirma una toma.</p>
      <p role="status" aria-live="polite"></p><button id="device-refresh" type="button" class="secondary">Actualizar datos</button><div id="device-secret" class="message" hidden></div>
      ${d?'':`<section class="device-unlinked-preview" aria-label="Tu dispensador aún sin vincular">${devicePicture()}</section>`}
      <details class="surface device-linking" ${d?'':'open'}><summary>Vincular o unirse a un pastillero</summary><div class="stack"><form id="device-create"><label>Nombre del equipo<input name="name" required maxlength="60" placeholder="Pastillero de casa"></label><button>Vincular nuevo equipo</button></form>
      <form id="device-join"><label>Invitación familiar<input name="invitation" required autocomplete="off"></label><button>Unirme</button></form></div></details>
      <div id="device-list" class="stack"></div>
      ${d?`<div data-embedded-control></div><details class="surface device-setup"><summary>Configuración familiar · Medicamentos, inventario y horarios</summary><h2>${esc(d.name)}</h2><p>Permiso: ${esc(({owner:'Propietario',caregiver:'Cuidador',viewer:'Usuario de consulta'})[d.role])}</p>
      <p>Última conexión: ${d.lastSeen?esc(new Date(d.lastSeen).toLocaleString('es-PE',{timeZone:'America/Lima'})):'Aún no conectado'}</p>
      ${d.lowStock.length?`<p class="message" role="alert">Quedan pocas unidades en las casillas ${d.lowStock.join(', ')}. Revisa y repón el contenido.</p>`:''}
      <form id="device-slots"><div class="stack">${d.slots.map(s=>`<fieldset class="surface"><legend>Casilla ${s.slot}</legend>
      <label>Persona y tratamiento<select name="t${s.slot}" ${d.role==='owner'?'':'disabled'}><option value="">Sin asignar</option>
      ${d.treatments.filter(t=>t.compartimento===s.slot||t.id===s.treatmentId).map(t=>`<option value="${esc(t.id)}" ${s.treatmentId===t.id?'selected':''}>${esc(d.patients.find(p=>p.id===t.patientId)?.name)} · ${esc(t.medicamento)}</option>`).join('')}</select></label>
      <label>Unidades restantes estimadas<input name="stock${s.slot}" type="number" min="0" max="10000" required value="${s.stock}" ${edit?'':'disabled'}></label>
      <label>Unidades por acceso<input name="units${s.slot}" type="number" min="1" max="100" required value="${s.units}" ${edit?'':'disabled'}></label>
      <label>Cómo estimar el inventario<select name="mode${s.slot}" ${edit?'':'disabled'}><option value="SCHEDULED_ACCESS" ${s.stockMode!=='HAND_ACCESS'?'selected':''}>Acceso durante el recordatorio (anterior)</option><option value="HAND_ACCESS" ${s.stockMode==='HAND_ACCESS'?'selected':''}>Una unidad por cada entrada de mano</option></select></label>
      <label>Avisar cuando queden<input name="threshold${s.slot}" type="number" min="0" max="10000" required value="${s.threshold}" ${edit?'':'disabled'}></label>
      <label><input name="auto${s.slot}" type="checkbox" ${s.decrementOnAccess?'checked':''} ${edit?'':'disabled'}>Descontar unidades estimadas al detectar acceso</label>
      <label><input name="recount${s.slot}" type="checkbox" ${edit?'':'disabled'}>He contado o repuesto esta casilla</label>
      <small>Para entradas de mano, usa 1 unidad por acceso. El saldo es estimado: cuenta y corrige al reponer. Cambiar el medicamento no borra los movimientos anteriores.</small></fieldset>`).join('')}</div>
      <p>Primero registra la persona y su medicamento en <a href="/tratamientos/">Tratamientos</a>, indicando el compartimento físico del 1 al 4. Después asígnalo aquí y carga el saldo inicial. Los tratamientos históricos conservan su numeración.</p>
      ${edit?'<button>Guardar casillas y reposición</button>':''}</form>
      ${edit?`<h3>Horarios del equipo</h3><div class="stack">${d.slots.filter(s=>s.treatmentId).map(s=>{const t=d.treatments.find(t=>t.id===s.treatmentId);return t?`<form class="device-schedule surface" data-id="${esc(t.id)}"><h4>Casilla ${s.slot}: ${esc(t.medicamento)}</h4><label>Horarios de Perú<input name="horarios" required value="${esc(t.horarios.join(', '))}" placeholder="08:00, 20:00"></label><label>Desde<input name="fechaInicio" type="date" required value="${dateInput(t.fechaInicio)}"></label><label>Hasta (opcional)<input name="fechaFin" type="date" value="${t.fechaFin===null?'':dateInput(t.fechaFin)}"></label><label><input name="activo" type="checkbox" ${t.activo?'checked':''}>Activo</label><button>Guardar horarios</button></form>`:''}).join('')}</div>`:''}
      ${d.role==='owner'?`<h3>Familia</h3><button data-invite="caregiver" type="button">Invitar cuidador</button><button data-invite="viewer" type="button">Invitar usuario de consulta</button><button id="device-rotate" type="button" class="secondary">Renovar clave del equipo</button>
      ${Object.entries(d.members).filter(([id])=>id!==uid).map(([id,role])=>`<p>${esc(id)} · ${esc(role)} <button data-remove="${esc(id)}" type="button">Retirar acceso</button></p>`).join('')}`:''}</details>
      <section class="surface"><h2>Actividad reciente del equipo</h2><p>Los accesos detectados se conservan separados de las tomas registradas manualmente.</p>
      ${d.events.some(e=>e.stockReviewRequired)?'<p class="message" role="alert">Hay accesos que requieren revisar el saldo por su hora desconocida o una reposición posterior. No se descontaron automáticamente.</p>':''}
      ${d.events.map(e=>`<p>Casilla ${e.slot} · ${esc(({ALERT:'Recordatorio',SILENCED:'Sonido silenciado',ACCESS:'Acceso detectado',MISSED:'Sin acceso dentro del plazo'})[e.kind])} · ${esc(new Date(e.observedAt??e.receivedAt).toLocaleString('es-PE',{timeZone:'America/Lima'}))}${e.observedAt===null?' (hora de recepción)':''}${e.stockApplied?' · stock estimado actualizado':''}</p>`).join('')||'<p>Aún no hay eventos.</p>'}</section>`:''}`;
    if(d){const assignments=d.slots.map(s=>({slot:s.slot,medication:d.treatments.find(t=>t.id===s.treatmentId)?.medicamento}));if(preserved){root.querySelector('[data-embedded-control]').replaceWith(preserved.element);control=preserved;control.updateAssignments(assignments);}else control=mountDeviceControl(root.querySelector('[data-embedded-control]'),user,{deviceId:d.id,assignments});controlId=d.id;}
    refreshList().catch(e=>message(e.message));
  }
  async function refreshList(){const data=await api();const el=root.querySelector('#device-list');if(el)el.innerHTML=data.devices.map(d=>`<button class="secondary" data-device="${esc(d.id)}">${esc(d.name)}${d.lowStock.length?' · Reponer contenido':''}</button>`).join('')||'<p>No hay equipos vinculados.</p>';const requested=new URLSearchParams(window.location.search).get('equipo');if(!current){const selected=data.devices.find(d=>d.id===requested)||(data.devices.length===1?data.devices[0]:null);if(selected)await load(selected.id);}}
  root.onclick=async event=>{
    const button=event.target.closest('button');if(!button||busy)return;
    if(button.closest('[data-embedded-control]'))return;
    try{
      if(control&&!control.canLeave())throw Error('Espera a que termine la solicitud al equipo.');
      busy=true;
      if(button.id==='device-refresh'){if(dirty)throw Error('Guarda primero los cambios de las casillas u horarios.');if(current)await load(current.id);else await refreshList();}
      if(button.dataset.device){if(dirty&&!window.confirm('Hay cambios sin guardar. ¿Quieres descartarlos?'))return;dirty=false;await load(button.dataset.device);}
      if(button.dataset.invite){const r=await api(current.id+'/invitations/','POST',{role:button.dataset.invite});message('Invitación privada, válida una hora y un solo uso: '+r.invitation);}
      if(button.dataset.remove){await api(current.id+'/remove-member/','POST',{memberUid:button.dataset.remove});await load(current.id);}
      if(button.id==='device-rotate'){const r=await api(current.id+'/credential/','POST',{});secrets(r);message('La clave anterior dejó de funcionar. Configura el equipo con la nueva.');}
    }catch(e){message(e.message);}finally{busy=false;}
  };
  root.onsubmit=async event=>{
    event.preventDefault();event.stopPropagation();if(busy)return;busy=true;
    const f=event.target,v=Object.fromEntries(new FormData(f));
    if(f.id==='device-slots'&&current.role!=='owner')for(const s of current.slots)v['t'+s.slot]=s.treatmentId??'';
    try{
      if(control&&!control.canLeave())throw Error('Espera a que termine la solicitud al equipo.');
      if(f.id==='device-create'){const r=await api('','POST',{name:v.name});await load(r.id);secrets(r);}
      if(f.id==='device-join'){const r=await api('accept/','POST',{invitation:v.invitation.trim()});await load(r.id);}
      if(f.id==='device-slots'){const slots=current.slots.map(s=>({slot:s.slot,treatmentId:v['t'+s.slot]||null,stock:Number(v['stock'+s.slot]),units:Number(v['units'+s.slot]),threshold:Number(v['threshold'+s.slot]),stockMode:v['mode'+s.slot],decrementOnAccess:v['auto'+s.slot]==='on',recount:v['recount'+s.slot]==='on'}));current=await api(current.id+'/','PUT',{revision:current.revision,slots});draw();message('Configuración guardada. El equipo la recibirá al sincronizar.');}
      if(f.classList.contains('device-schedule')){const t=current.treatments.find(t=>t.id===f.dataset.id);current=await api(current.id+'/schedule/','POST',{treatmentId:t.id,revision:t.revision,horarios:v.horarios.split(',').map(h=>h.trim()),fechaInicio:epochDay(v.fechaInicio),fechaFin:v.fechaFin?epochDay(v.fechaFin):null,activo:v.activo==='on'});draw();message('Horario guardado en Firebase.');}
      dirty=false;
    }catch(e){message(e.message);}finally{busy=false;}
  };
  root.oninput=()=>{dirty=true;};
  root.onchange=event=>{dirty=true;const name=event?.target?.name;if(name?.startsWith('mode')&&event.target.value==='HAND_ACCESS'){const field=root.querySelector(`[name="units${name.slice(4)}"]`);if(field)field.value='1';}};
  const timer=setInterval(async()=>{
    if(!root.isConnected){clearInterval(timer);return;}
    if(!current||busy||dirty||!control?.canLeave()||document.hidden)return;
    busy=true;
    try{const next=await api(current.id+'/');if(JSON.stringify(next)!==JSON.stringify(current)){current=next;draw();}}
    catch(e){message(e.message);}finally{busy=false;}
  },30000);
  draw();
  const hidePrivate=()=>{if(document.hidden){const secret=root.querySelector('#device-secret');if(secret){secret.textContent='';secret.hidden=true;}message('');}};
  document.addEventListener('visibilitychange',hidePrivate);
  return {
    element:root,
    canLeave:()=>!busy&&(!control||control.canLeave())&&(!dirty||window.confirm('Hay cambios sin guardar en el pastillero. ¿Quieres salir?')),
    close(){alive=false;control?.close();for(const controller of requests)controller.abort();clearInterval(timer);document.removeEventListener('visibilitychange',hidePrivate);root.onclick=null;root.onsubmit=null;root.oninput=null;root.onchange=null;root.replaceChildren();},
  };
}
