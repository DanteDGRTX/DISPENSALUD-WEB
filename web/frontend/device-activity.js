export const commandStatuses={pending:'Pendiente de confirmación',received:'Recibida por el equipo',executed:'Aplicada por el equipo',error:'El equipo informó un error',expired:'Vencida · Sin confirmación',superseded:'Reemplazada por una orden posterior'};
export const commandResults={OK:'Confirmada',REMINDER_ACTIVE:'Hay un recordatorio activo. Tiene prioridad.',EXPIRED:'La orden venció antes de aplicarse.',STALE_SEQUENCE:'El equipo descartó una orden antigua.',STORAGE_ERROR:'El equipo no pudo guardar la orden de forma segura.',INVALID_COMMAND:'El equipo rechazó la orden.',CLOCK_UNTRUSTED:'El equipo necesita verificar su hora.',TEST_MODE_ACTIVE:'Sal del modo de prueba de botones antes de enviar esta orden.',ACCESS_REVOKED:'La orden se canceló porque se retiró el permiso de quien la solicitó.',NO_CONFIRMATION:'El equipo no confirmó dentro del plazo.',NEWER_COMMAND:'Se envió una orden más reciente.',CONNECTION_RESET:'El equipo reinició o recuperó la conexión. No se repetirá la prueba anterior.',NO_ACTIVE_REMINDER:'Ya no hay un aviso activo para silenciar.',REMINDER_CHANGED:'El aviso cambió. La orden anterior no silenciará el nuevo recordatorio.'};
export const commandActions={SET_LED:'Cambiar luz',GET_STATUS:'Consultar estado',LED_TEST:'Prueba breve de luces',TEST_MODE:'Modo de prueba de botones',SILENCE_REMINDER:'Apagar luz y silenciar aviso',BUZZER_TEST:'Prueba breve de sonido'};
export const hardwareActions={BUTTON_PRESSED:'Botón físico pulsado',SENSOR_CHANGED:'Sensor de acceso',LED_CHANGED:'Cambio de luz informado',MODE_CHANGED:'Modo de prueba',HARDWARE_ERROR:'Error de hardware',BUZZER_CHANGED:'Cambio de sonido informado',REMINDER_SILENCED:'Aviso silenciado'};

const slotText=slot=>Number.isInteger(slot)&&slot>=1&&slot<=4?' · Casilla '+slot:'';
const bounded=map=>{while(map.size>256)map.delete(map.keys().next().value);};
function commandNotice(command){
  return 'Solicitud remota: '+(commandActions[command.action]||'Control del equipo')+slotText(command.slot)+
    '. '+(commandStatuses[command.status]||'Estado por consultar')+'.'+
    (command.resultCode&&commandResults[command.resultCode]?' '+commandResults[command.resultCode]:'');
}
function hardwareNotice(event){
  if(event.kind==='BUTTON_PRESSED'&&event.value)return 'Botón físico pulsado'+slotText(event.slot)+'. No confirma una toma.';
  if(event.kind==='REMINDER_SILENCED')return 'El equipo informó aviso silenciado'+slotText(event.slot)+'. No confirma una toma.';
  if(event.stockApplied)return 'Retiro estimado de una unidad'+slotText(event.slot)+'. La toma se confirma por separado.';
  return '';
}

// Uses persisted record identities, never writes alerts or repeats a control action.
// Initial history is a baseline; polling only announces subsequently observed changes.
export function createDeviceActivityTracker(){
  let deviceId=null;
  const commands=new Map(),hardware=new Map();
  return data=>{
    const first=deviceId!==data.deviceId,notices=[];
    if(first){deviceId=data.deviceId;commands.clear();hardware.clear();}
    for(const command of data.commands){
      if(!first&&commands.get(command.id)!==command.status)notices.push({at:command.completedAt||command.createdAt||0,text:commandNotice(command)});
      commands.set(command.id,command.status);
    }
    for(const event of data.hardwareEvents){
      const text=hardwareNotice(event);
      if(!first&&!hardware.has(event.id)&&text)notices.push({at:event.receivedAt||event.observedAt||0,text});
      hardware.set(event.id,true);
    }
    bounded(commands);bounded(hardware);
    return notices.sort((a,b)=>a.at-b.at).slice(-3).map(notice=>notice.text);
  };
}
