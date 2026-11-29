// Keep the supplied product image intact. Live SVG/HTML layers cover its sample
// display and neutralize the four illustrated lights until reported by the ESP32.
let serial=0;
const slots=[{x:880,y:440},{x:960,y:230},{x:1560,y:310},{x:1570,y:552}];
export function devicePicture(){
  const id='device-picture-'+(++serial),src='/static/portal/product/images/pastillero-control.png';
  return `<figure class="dispenser-picture-stage"><div class="dispenser-picture" data-picture-state="unlinked">
    <svg viewBox="0 0 2240 1910" class="dispenser-picture-art" aria-hidden="true" focusable="false">
      <defs><filter id="${id}-off" color-interpolation-filters="sRGB"><feColorMatrix type="saturate" values="0"/><feComponentTransfer><feFuncR type="table" tableValues="0 .25 .5 .65 .65"/><feFuncG type="table" tableValues="0 .25 .5 .65 .65"/><feFuncB type="table" tableValues="0 .25 .5 .65 .65"/></feComponentTransfer></filter>
      ${slots.map((s,i)=>`<clipPath id="${id}-led-${i+1}"><circle cx="${s.x}" cy="${s.y}" r="76"/></clipPath>`).join('')}</defs>
      <image href="${src}" width="2240" height="1910"/>
      ${slots.map((s,i)=>`<g data-picture-led="${i+1}" data-output="unknown" clip-path="url(#${id}-led-${i+1})"><image href="${src}" width="2240" height="1910" filter="url(#${id}-off)"/><circle cx="${s.x}" cy="${s.y}" r="17" fill="#294452" stroke="#a2b8c2" stroke-width="3"/></g><text x="${s.x+90}" y="${s.y+20}" class="picture-slot-number">${i+1}</text>`).join('')}
      <polygon points="653,664 1589,842 1549,1124 613,947" class="picture-display-cover"/>
      <g transform="translate(716 758) rotate(11)"><text class="picture-display-brand">DispenSalud</text><text y="86" class="picture-display-state" data-picture-screen>Sin equipo vinculado</text></g>
    </svg>
    ${slots.map((_,i)=>`<button type="button" class="picture-button picture-button-${i+1}" data-picture-slot="${i+1}" data-slot="${i+1}" aria-label="Casilla ${i+1}: vincula el equipo para controlar su luz" aria-pressed="mixed" disabled><span>${i+1}</span></button>`).join('')}
    </div><figcaption><strong>Controla las cuatro luces de tu pastillero</strong><p data-picture-notice>Primero vincula o selecciona tu equipo. Los cuatro botones se habilitarán aquí cuando el ESP32 informe conexión compatible.</p><small>Diseño ilustrativo. Las luces muestran la salida informada por el programa; las pastillas dibujadas no representan el saldo.</small></figcaption></figure>`;
}

function pictureNotice(online,supported,edit){
  if(!online)return 'Esperando comunicación del equipo. Los estados anteriores pueden haber cambiado.';
  if(!supported)return 'El equipo debe informar que admite control remoto.';
  if(!edit)return 'Tu permiso es de consulta. Puedes ver las luces y el inventario.';
  return 'Pulsa un botón de la imagen para solicitar encender o apagar esa luz. También tienes botones grandes debajo. El resultado se mostrará cuando el equipo lo informe.';
}
function updateSlot(picture,data,slot,{ready,busy,online}){
    const output=data?.reported?.leds?.[slot-1],desired=data?.desired?.[String(slot)];
    const command=desired?data.commands?.find(row=>row.id===desired.commandId):null;
    const pending=!!command&&['pending','received'].includes(command.status);
    const requestOn = !(pending ? desired.on : output === true);
    const button=picture.querySelector(`[data-picture-slot="${slot}"]`);
    const label=output===true?'encendida informada':output===false?'apagada informada':'sin estado informado';
    button.disabled=busy||!ready;
    button.dataset.controlAction=requestOn?'on':'off';
    button.dataset.pending=String(pending);
    button.setAttribute('aria-pressed',typeof output==='boolean'?String(output):'mixed');
    button.setAttribute('aria-label',`Casilla ${slot}: ${label}${pending?', solicitud pendiente':''}. Solicitar ${requestOn?'encender':'apagar'} LED ${slot}`);
    const led=picture.querySelector(`[data-picture-led="${slot}"]`);
    led.dataset.output=typeof output==='boolean'?(output?'on':'off'):'unknown';
    led.dataset.stale=String(!online);
}
export function updateDevicePicture(root,data,busy=false,failure=''){
  const picture=root.querySelector('.dispenser-picture');if(!picture)return;
  const supported=data?.protocol===2&&data.capabilities?.includes('SET_LED');
  const online=data?.connection?.status==='online'&&!failure;
  const edit=['owner','caregiver'].includes(data?.role),ready=supported&&online&&edit&&!!data?.reported;
  picture.dataset.pictureState=online?'online':data?'waiting':'unlinked';
  picture.querySelector('[data-picture-screen]').textContent=online?'Equipo conectado':data?'Esperando conexión':'Sin equipo vinculado';
  if(data)root.querySelector('[data-picture-notice]').textContent=pictureNotice(online,supported,edit);
  for(const slot of [1,2,3,4])updateSlot(picture,data,slot,{ready,busy,online});
}
