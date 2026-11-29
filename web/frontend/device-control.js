import {devicePicture,updateDevicePicture} from './device-picture.js';
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const time=value=>value?new Date(value).toLocaleString('es-PE',{timeZone:'America/Lima'}):'Sin información';
const statuses={pending:'Pendiente de confirmación',received:'Recibida por el equipo',executed:'Aplicada por el equipo',error:'El equipo informó un error',expired:'Vencida · Sin confirmación',superseded:'Reemplazada por una orden posterior'};
const results={OK:'Confirmada',REMINDER_ACTIVE:'Hay un recordatorio activo. Tiene prioridad.',EXPIRED:'La orden venció antes de aplicarse.',STALE_SEQUENCE:'El equipo descartó una orden antigua.',STORAGE_ERROR:'El equipo no pudo guardar la orden de forma segura.',INVALID_COMMAND:'El equipo rechazó la orden.',CLOCK_UNTRUSTED:'El equipo necesita verificar su hora.',TEST_MODE_ACTIVE:'Sal del modo de prueba de botones antes de enviar esta orden.',ACCESS_REVOKED:'La orden se canceló porque se retiró el permiso de quien la solicitó.',NO_CONFIRMATION:'El equipo no confirmó dentro del plazo.',NEWER_COMMAND:'Se envió una orden más reciente.',CONNECTION_RESET:'El equipo reinició o recuperó la conexión. No se repetirá la prueba anterior.'};
const actions={SET_LED:'Cambiar luz',GET_STATUS:'Consultar estado',LED_TEST:'Prueba breve de luces',TEST_MODE:'Modo de prueba de botones'};
const hardware={BUTTON_PRESSED:'Botón pulsado',SENSOR_CHANGED:'Sensor de acceso',LED_CHANGED:'Cambio de luz informado',MODE_CHANGED:'Modo de prueba',HARDWARE_ERROR:'Error de hardware'};

export function mountDeviceControl(root,user,options={}){
  let alive=true,busy=false,selected=options.deviceId||'',data=null,notice='',failure='',draft=null,ticket=0,localCommandId='',model=null,modelLoading=false;
  const requests=new Set();
  root.dataset.uid=user.uid;
  root.innerHTML=(options.deviceId?'':'<h1>Control del dispensador</h1><p><a href="/equipo/">← Volver a Mi pastillero</a></p><button type="button" class="secondary" data-control-action="reload-list">Volver a consultar equipos</button><div data-control-list></div>')+'<p role="status" aria-live="polite">Consultando el equipo…</p>'+devicePicture()+'<details class="surface dispenser-orbit"><summary>Ver también el modelo 3D giratorio</summary><figure class="dispenser-stage"><div class="dispenser-model" data-model-state="loading"></div><figcaption>Arrastra horizontalmente para girarlo.<p class="model-fallback">La vista 3D se carga al abrir este apartado. Los controles de la imagen principal funcionan también sin WebGL.</p></figcaption></figure></details><div data-control-panel></div>';
  const message=root.querySelector('[role=status]'),panel=root.querySelector('[data-control-panel]');
  const modelHost=root.querySelector('.dispenser-model');
  const orbit=root.querySelector('.dispenser-orbit');
  orbit.ontoggle=()=>{if(orbit.open)updateModel();};
  function updateModel(){
    if(!data||!alive||!orbit.open)return;
    const enabled=!busy&&!failure&&data.connection.status==='online'&&data.protocol===2&&data.capabilities.includes('SET_LED')&&['owner','caregiver'].includes(data.role);
    if(model){model.update({enabled,leds:data.reported?.leds});return;}
    if(modelLoading)return;modelLoading=true;
    import('/static/portal/firebase/dispenser-3d.js').then(module=>{
      if(!alive)return;
      model=module.createDispenserModel(modelHost,slot=>{
        const action=data?.reported?.leds[slot-1]?'off':'on';
        root.querySelector(`[data-control-action="${action}"][data-slot="${slot}"]`)?.click();
      });updateModel();
    }).catch(()=>{if(alive){modelHost.dataset.modelState='unavailable';root.querySelector('.model-fallback').textContent='La vista 3D no está disponible en este navegador. Puedes usar los cuatro controles de abajo.';}});
  }
  async function api(path,method='GET',body){
    if(!alive||!root.isConnected)throw Error('La sesión cambió.');
    const controller=new AbortController();requests.add(controller);
    const timeout=setTimeout(()=>controller.abort(),12000);
    try{
      const token=await user.getIdToken();
      if(!alive)throw Error('La sesión cambió.');
      const response=await fetch('/api/devices/v1/'+path,{method,credentials:'omit',cache:'no-store',signal:controller.signal,
        headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});
      let result;try{result=await response.json();}catch{throw Error('No se pudo leer el servicio del pastillero. Reintenta.');}
      if(!response.ok)throw Error(result.error||'No se pudo completar la solicitud.');
      if(!alive)throw Error('La sesión cambió.');
      return result;
    }finally{clearTimeout(timeout);requests.delete(controller);}
  }
  function draw(){
    if(!alive)return;
    message.textContent=failure||notice;
    updateDevicePicture(root,data,busy,failure);
    if(!data)return;
    updateModel();
    const supported=data.protocol===2&&data.capabilities.includes('SET_LED'),edit=data.role==='owner'||data.role==='caregiver';
    const connected=data.connection.status==='online'&&!failure,reported=data.reported;
    const connection=failure?'No se puede actualizar la conexión':({online:'Conectado · Comunicación reciente',offline:'Sin conexión reciente',unknown:'Estado desconocido'})[data.connection.status];
    const focus=panel.querySelector(':focus');const focusAction=focus?.dataset.controlAction,focusSlot=focus?.dataset.slot;
    panel.innerHTML=`<section class="surface control-summary"><h2>${esc(data.name)}</h2><p class="control-connection ${connected?'online':'stale'}">${esc(connection)}</p>
      <p>Última comunicación: ${esc(time(data.connection.lastCommunicationAt))}</p>
      ${!supported?'<p class="message">Este equipo todavía no ha informado que admite control remoto. Luis debe cargar el firmware compatible. La agenda y los eventos anteriores siguen disponibles.</p>':''}
      ${!connected&&reported?'<p class="message">Los estados mostrados son antiguos. Pueden haber cambiado en el dispensador.</p>':''}
      ${!edit?'<p>Tu permiso es de consulta. El propietario o un cuidador autorizado puede enviar órdenes.</p>':''}
      <p>El equipo consulta órdenes aproximadamente cada 15 segundos. La confirmación suele tardar hasta 25 segundos con una red estable; puede tardar más o vencer.</p>
      <button data-control-action="refresh" type="button" class="secondary">Actualizar estado</button>
      <button data-control-action="GET_STATUS" type="button" ${!supported||!edit?'disabled':''}>Pedir estado al equipo</button>
      ${draft?'<button data-control-action="retry" type="button">Reintentar la misma orden</button>':''}</section>
      <div class="control-slots">${[1,2,3,4].map(slot=>{
        const index=slot-1,desired=data.desired[String(slot)],command=desired?data.commands.find(c=>c.id===desired.commandId):null;
        const output=reported?reported.leds[index]? 'El equipo informa encendida':'El equipo informa apagada':'Sin datos del equipo';
        const sensor=reported?.sensors[index],button=reported?.buttons[index];
        const stock=data.inventory?.find(item=>item.slot===slot),assignment=options.assignments?.find(item=>item.slot===slot);
        return `<section class="surface control-slot" data-control-slot="${slot}"><h2><span class="slot-number">${slot}</span> Compartimento ${slot}</h2>
          <p class="slot-medication">${esc(assignment?.medication||'Sin medicamento asignado')}</p>
          ${stock?`<p class="slot-balance"><strong>${stock.stock}</strong> unidades estimadas</p>${stock.lowStock?'<p class="message stock-warning" role="alert">Quedan pocas pastillas. Pide a tu familiar que reponga este compartimento.</p>':''}
          <p class="fine">${stock.decrementOnAccess?(stock.stockMode==='HAND_ACCESS'?(stock.handAccessSupported?'Se estima una unidad retirada por cada nueva entrada de mano.':'Pendiente: Luis debe actualizar el firmware para estimar las entradas de mano.'):'Descuento estimado asociado al recordatorio. No cuenta todos los accesos.'):'Saldo manual. El descuento automático está desactivado.'}</p>`:'<p class="fine">El inventario de este equipo todavía no está disponible.</p>'}
          <p class="control-output">Luz: <strong>${esc(output)}</strong></p>
          <p>Sensor: ${sensor===null||sensor===undefined?'Sin datos':sensor?'Acceso detectado':'Sin acceso detectado'}</p>
          <p>Botón: ${button===null||button===undefined?'Sin datos':button?'Pulsado':'Libre'}</p>
          ${reported?.reminderActive[index]?'<p class="message">Recordatorio activo · Tiene prioridad sobre las pruebas.</p>':''}
          <p>Último informe: ${esc(time(reported?.receivedAt))}</p>
          <p>Última solicitud: ${desired?(desired.on?'Encender':'Apagar'):'Ninguna'}</p>
          ${desired?`<p>Enviada: ${esc(time(desired.requestedAt))}</p><p>Orden: ${esc(command?statuses[command.status]:'Consultar actividad reciente')}</p>${command?.resultCode?`<p>${esc(results[command.resultCode]||'Resultado pendiente de revisión')}</p>`:''}`:''}
          <div class="control-actions"><button type="button" data-control-action="on" data-slot="${slot}" ${!supported||!edit?'disabled':''}>Encender LED ${slot}</button>
          <button type="button" class="secondary" data-control-action="off" data-slot="${slot}" ${!supported||!edit?'disabled':''}>Apagar LED ${slot}</button></div><small>Orden temporal de hasta 30 segundos. No registra una toma ni descuenta contenido.</small></section>`;
      }).join('')}</div>
      <details class="surface control-tests"><summary>Pruebas del equipo con Luis</summary><p>Los recordatorios tienen prioridad. Las pruebas terminan automáticamente y se cancelan al reiniciar o recuperar la conexión.</p>
        <p>Prueba de botones: ${reported?.testModeUntil&&reported.testModeUntil>data.serverNow?'Activa hasta '+esc(time(reported.testModeUntil)):'No informada como activa'}</p>
        <button type="button" data-control-action="LED_TEST" ${!supported||!edit?'disabled':''}>Probar las cuatro luces durante 5 segundos</button>
        <button type="button" data-control-action="test-on" ${!supported||!edit?'disabled':''}>Probar botones durante 60 segundos</button>
        <button type="button" class="secondary" data-control-action="test-off" ${!supported||!edit?'disabled':''}>Salir del modo de prueba</button>
        <p>En este modo, cada botón permite probar su luz durante 2 segundos. Fuera del modo de prueba conserva su función de silenciar el recordatorio.</p>
        <p>El estado informado confirma la salida que aplicó el programa. Luis debe observar el montaje para comprobar que el LED físico funciona.</p>
        ${reported?.telemetryError?'<p class="message error">El equipo informó un problema al guardar la actividad de hardware. Revisa su memoria; los recordatorios conservan su función.</p>':''}</details>
      <section class="surface"><h2>Órdenes recientes</h2>${data.commands.slice(0,12).map(c=>`<article class="control-event"><strong>${esc(actions[c.action])}${c.slot?' · Compartimento '+c.slot:''}</strong><p>${esc(statuses[c.status])} · ${esc(time(c.createdAt))}</p>${c.resultCode?`<p>${esc(results[c.resultCode]||'Resultado pendiente de revisión')}</p>`:''}</article>`).join('')||'<p>Aún no hay órdenes.</p>'}</section>
      <section class="surface"><h2>Actividad física reciente</h2><p>Un botón, una luz o un sensor no confirman una toma de medicamento.</p>${data.hardwareEvents.slice(0,16).map(e=>`<article class="control-event"><strong>${esc(hardware[e.kind])}${e.slot?' · Compartimento '+e.slot:''}</strong><p>${e.value?'Activo':'Inactivo'} · ${esc(time(e.observedAt??e.receivedAt))}${e.observedAt===null?' (hora de recepción)':''}</p>${e.stockApplied?'<p>Retiro estimado: 1 unidad. La toma se confirma por separado.</p>':''}${e.stockReviewRequired?'<p class="message">Revisa el saldo: este acceso no pudo descontarse de forma segura.</p>':''}</article>`).join('')||'<p>Aún no hay actividad de hardware informada.</p>'}</section>`;
    panel.querySelectorAll('button').forEach(button=>{button.disabled=button.disabled||busy;});
    if(focusAction){const target=[...panel.querySelectorAll('button')].find(b=>b.dataset.controlAction===focusAction&&b.dataset.slot===focusSlot);target?.focus({preventScroll:true});}
  }
  async function refresh(){
    if(!selected)return;
    const generation=++ticket,next=await api(selected+'/control/');
    if(generation!==ticket||!alive)return;
    data=next;failure='';
    const local=next.commands.find(c=>c.id===localCommandId);
    if(local?.status==='executed')notice='El equipo confirmó la orden. Consulta el estado informado de la luz.';
    else if(local&&['error','expired','superseded'].includes(local.status))notice=results[local.resultCode]||statuses[local.status];
    draw();
  }
  async function send(body){
    draft=body;localCommandId=body.requestId;await api(selected+'/commands/','POST',body);draft=null;
    notice='Solicitud guardada. Esperando que el equipo informe el resultado.';
    await refresh();
  }
  root.onclick=async event=>{
    const button=event.target.closest('button');if(!button||button.disabled||busy)return;
    const action=button.dataset.controlAction,id=button.dataset.controlDevice;
    if(!action&&!id)return;
    busy=true;failure='';draw();
    try{
      if(action==='reload-list'){selected='';data=null;draft=null;notice='';localCommandId='';panel.replaceChildren();await start();}
      else if(id){selected=id;data=null;draft=null;notice='';localCommandId='';await refresh();}
      else if(action==='refresh')await refresh();
      else if(action==='retry'&&draft)await send(draft);
      else{
        const body={requestId:crypto.randomUUID().replaceAll('-',''),action,parameters:{},expiresInMs:45000};
        if(action==='on'||action==='off'){body.action='SET_LED';body.slot=Number(button.dataset.slot);body.parameters={on:action==='on',durationMs:30000};}
        if(action==='LED_TEST')body.parameters={durationMs:5000};
        if(action==='test-on'||action==='test-off'){body.action='TEST_MODE';body.parameters={enabled:action==='test-on',durationMs:60000};}
        await send(body);
      }
    }catch(error){failure=(error.name==='AbortError'?'La red tardó demasiado.':error.message)+(draft?' No se confirmó el envío. Reintenta la misma orden para evitar duplicados.':'');}
    finally{busy=false;draw();}
  };
  async function start(){
    try{
      if(options.deviceId){await refresh();draw();return;}
      const {devices}=await api('');if(!alive)return;
      root.querySelector('[data-control-list]').innerHTML=devices.map(d=>`<button type="button" class="secondary" data-control-device="${esc(d.id)}">${esc(d.name)}</button>`).join('')||'<p>No tienes un equipo vinculado. Vuelve a Mi pastillero para vincularlo.</p>';
      const requested=new URLSearchParams(window.location.search).get('equipo');
      selected=devices.find(d=>d.id===requested)?.id||(devices.length===1?devices[0].id:'');
      notice=devices.length>1&&!selected?'Elige el equipo que quieres consultar.':'';await refresh();draw();
    }catch(error){failure=error.message;draw();}
  }
  const timer=setInterval(async()=>{if(!alive||busy||document.hidden||!selected)return;busy=true;try{await refresh();}catch(error){failure='No pudimos actualizar. '+error.message;}finally{busy=false;draw();}},5000);
  start().catch(()=>{if(alive)message.textContent='No pudimos iniciar el control. Vuelve a consultar tus equipos.';});
  return {element:root,canLeave:()=>!busy,updateAssignments(assignments){options.assignments=assignments;draw();},close(){alive=false;ticket++;clearInterval(timer);model?.dispose();for(const controller of requests)controller.abort();root.onclick=null;root.replaceChildren();}};
}

export function mountDeviceSummary(root,user){
  let alive=true,pending=false;
  async function refresh(){
    if(!alive||pending||document.hidden)return;
    pending=true;
    const api=async path=>{
      const token=await user.getIdToken();if(!alive)throw Error('Sesión cerrada');
      const response=await fetch('/api/devices/v1/'+path,{headers:{Authorization:'Bearer '+token},credentials:'omit',cache:'no-store',signal:AbortSignal.timeout(12000)});
      if(!response.ok)throw Error('No se pudo consultar el pastillero');return response.json();
    };
    try{
      const {devices}=await api('');const states=await Promise.all(devices.slice(0,3).map(d=>api(d.id+'/control/')));
      if(alive&&root.isConnected)root.innerHTML=states.map(s=>`<p><strong>${esc(s.name)}:</strong> ${esc(({online:'Con comunicación reciente',offline:'Sin comunicación reciente',unknown:'Todavía no sabemos si está conectado'})[s.connection.status])}</p>`).join('')||'<p>Aún no tienes un pastillero vinculado. Puedes añadirlo en Mi pastillero.</p>';
    }catch{if(alive&&root.isConnected)root.textContent='No pudimos consultar tu pastillero. Revisa tu conexión y vuelve a intentarlo.';}
    finally{pending=false;}
  }
  const timer=setInterval(refresh,30000);
  refresh().catch(()=>{if(alive&&root.isConnected)root.textContent='No pudimos consultar tu pastillero. Vuelve a intentarlo.';});
  return {close(){alive=false;clearInterval(timer);}};
}
