import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Window} from 'happy-dom';
import {mountDeviceControl} from '../frontend/device-control.js';
import {createDeviceActivityTracker} from '../frontend/device-activity.js';

const tick=()=>new Promise(resolve=>setTimeout(resolve,0));
const id='a'.repeat(24);
const sample=()=>({schema:2,serverNow:Date.now(),deviceId:id,name:'Pastillero ficticio',role:'owner',protocol:2,
  capabilities:['SET_LED','GET_STATUS','LED_TEST','TEST_MODE'],connection:{status:'online',lastCommunicationAt:Date.now()},
  reported:{leds:[false,false,false,false],sensors:[null,false,true,false],buttons:[false,false,false,false],reminderActive:[false,false,false,false],receivedAt:Date.now()},
  desired:{},commands:[],hardwareEvents:[]});
async function fixture(run,{role='owner',legacy=false,failPost=false,failList=false,initial={}}={}){
  const window=new Window({url:'https://www.dispensalud.site/equipo/control/'});
  const saved={window:globalThis.window,document:globalThis.document,fetch:globalThis.fetch};
  Object.assign(globalThis,{window,document:window.document});
  const state=sample(),posts=[];let failing=failPost,unavailable=failList;
  Object.assign(state,initial);
  state.role=role;if(legacy){state.protocol=null;state.capabilities=[];state.reported=null;state.connection.status='unknown';}
  globalThis.fetch=async(url,options)=>{
    if(unavailable&&url.endsWith('/api/devices/v1/')){unavailable=false;throw Error('Servicio de equipos no disponible.');}
    if(options.method==='POST'){
      const body=JSON.parse(options.body);posts.push(body);
      if(failing){failing=false;throw Error('Fallo controlado de red');}
      const command={id:body.requestId,action:body.action,slot:body.slot,status:'pending',createdAt:Date.now()};
      state.commands=[command];state.desired[String(body.slot)]={on:body.parameters.on,commandId:command.id,requestedAt:Date.now()};
      return {ok:true,json:async()=>({command,duplicate:posts.length>1})};
    }
    return {ok:true,json:async()=>url.endsWith('/control/')?structuredClone(state):{devices:[{id,name:state.name}]}};
  };
  const root=window.document.createElement('main');window.document.body.append(root);
  const controller=mountDeviceControl(root,{uid:'fixture-user',getIdToken:async()=>'fictitious-token'});
  const click=async action=>{const button=root.querySelector(`[data-control-action="${action}"]`);await root.onclick({target:button});await tick();};
  try{await tick();await tick();await run({root,state,posts,controller,click});}
  finally{controller.close();Object.assign(globalThis,saved);await window.happyDOM.close();}
}
test('requested light remains pending until a reported GPIO update arrives',async()=>{
  await fixture(async({root,state,posts,click})=>{
    assert.equal(root.querySelectorAll('[data-control-slot]').length,4);
    await click('on');
    const slot=root.querySelector('[data-control-slot="1"]');
    assert.match(slot.textContent,/Última solicitud: Encender/);
    assert.match(slot.textContent,/equipo informa apagada/);
    assert.match(slot.textContent,/Pendiente de confirmación/);
    assert.equal(posts[0].action,'SET_LED');assert.equal(posts[0].parameters.on,true);
    state.reported.leds[0]=true;state.commands[0].status='executed';state.commands[0].resultCode='OK';
    await click('refresh');assert.match(root.querySelector('[data-control-slot="1"]').textContent,/equipo informa encendida/);
    assert.match(root.querySelector('[role=status]').textContent,/equipo confirmó la orden/);
  });
});
test('unknown POST outcome retries the exact command ID and body',async()=>{
  await fixture(async({root,posts,click})=>{
    await click('on');assert.match(root.textContent,/No se confirmó el envío/);
    await click('retry');assert.equal(posts.length,2);assert.deepEqual(posts[0],posts[1]);
    assert.equal(root.querySelector('[data-control-action="retry"]'),null);
  },{failPost:true});
});
test('initial service failure stays visible and the user can reload the equipment list',async()=>{
  await fixture(async({root,click})=>{
    assert.match(root.querySelector('[role=status]').textContent,/Servicio de equipos no disponible/);
    assert.equal(root.querySelectorAll('[data-control-slot]').length,0);
    await click('reload-list');assert.equal(root.querySelectorAll('[data-control-slot]').length,4);
    assert.equal(root.querySelector('[role=status]').textContent,'');
  },{failList:true});
});
test('viewer and legacy firmware expose honest status without active controls',async()=>{
  await fixture(async({root})=>{assert.ok(root.querySelector('[data-control-action="on"]').disabled);assert.match(root.textContent,/permiso es de consulta/);},{role:'viewer'});
  await fixture(async({root})=>{assert.ok(root.querySelector('[data-control-action="on"]').disabled);assert.match(root.textContent,/Estado desconocido/);assert.match(root.textContent,/firmware compatible/);},{legacy:true});
});
test('expired commands, stale reports and reminder priority remain visible',async()=>{
  await fixture(async({root,state,click})=>{
    await click('on');state.commands[0].status='expired';state.commands[0].resultCode='CONNECTION_RESET';state.connection.status='offline';
    state.reported.reminderActive[0]=true;await click('refresh');
    assert.match(root.textContent,/Sin conexión reciente/);assert.match(root.textContent,/estados mostrados son antiguos/);
    assert.match(root.textContent,/No se repetirá la prueba anterior/);assert.match(root.textContent,/Tiene prioridad/);
  });
});

test('per-module inventory remains estimated, flags low stock and firmware pending',async()=>{
  await fixture(async({root,state,click})=>{
    state.inventory=[1,2,3,4].map(slot=>({slot,stock:slot-1,threshold:2,decrementOnAccess:true,stockMode:'HAND_ACCESS',lowStock:slot<4,handAccessSupported:false}));
    await click('refresh');
    assert.equal(root.querySelectorAll('.slot-balance').length,4);
    assert.match(root.querySelector('[data-control-slot="1"]').textContent,/0 unidades estimadas/);
    assert.match(root.textContent,/Quedan pocas pastillas/);assert.match(root.textContent,/actualizar el firmware/);
    state.hardwareEvents=[{kind:'SENSOR_CHANGED',slot:1,value:true,stockApplied:true,observedAt:Date.now()}];
    state.commands=[{id:'1'.repeat(32),action:'SET_LED',slot:1,status:'executed',createdAt:1,expiresAt:2}];
    await click('refresh');assert.match(root.textContent,/Retiro estimado: 1 unidad/);assert.match(root.textContent,/Aplicada por el equipo/);
    assert.doesNotMatch(root.textContent,/Toma confirmada/);
  });
});

test('the supplied picture controls real commands while reported lights stay independent of pending intent',async()=>{
  await fixture(async({root,state,posts,click})=>{
    assert.equal(root.querySelectorAll('[data-picture-slot]').length,4);
    assert.match(root.querySelector('.dispenser-picture-art image').getAttribute('href'),/pastillero-control.png$/);
    await root.onclick({target:root.querySelector('[data-picture-slot="1"]')});
    assert.equal(posts[0].slot,1);assert.equal(posts[0].parameters.on,true);
    assert.equal(root.querySelector('[data-picture-led="1"]').dataset.output,'off');
    assert.equal(root.querySelector('[data-picture-slot="1"]').dataset.pending,'true');
    await root.onclick({target:root.querySelector('[data-picture-slot="1"]')});
    assert.equal(posts[1].parameters.on,false,'The second click changes the requested intent without fabricating a reported light');
    state.connection.status='offline';state.reported.leds[0]=true;await click('refresh');
    const button=root.querySelector('[data-picture-slot="1"]');assert(button.disabled);
    await root.onclick({target:button});assert.equal(posts.length,2);
    assert.equal(root.querySelector('[data-picture-led="1"]').dataset.stale,'true');
  });
});

test('the optional rotating view loads only when opened and a WebGL failure leaves picture controls usable',async()=>{
  await fixture(async({root})=>{
    const orbit=root.querySelector('.dispenser-orbit');assert.equal(orbit.open,false);
    assert.equal(root.querySelector('.dispenser-model').dataset.modelState,'loading');
    orbit.open=true;orbit.ontoggle();await tick();await tick();
    assert.equal(root.querySelector('.dispenser-model').dataset.modelState,'unavailable');
    assert.equal(root.querySelector('[data-picture-slot="1"]').disabled,false);
  });
});

test('persisted history is silent initially; new remote orders, outcomes and physical buttons announce once',async()=>{
  const old={id:'old',action:'SET_LED',slot:1,status:'executed',createdAt:1};
  const button={id:'boot-1',kind:'BUTTON_PRESSED',slot:2,value:true,observedAt:2};
  await fixture(async({root,state,click,posts})=>{
    const notice=root.querySelector('[data-activity-notice]'),message=root.querySelector('[data-activity-message]');
    assert.equal(notice.hidden,true);await click('refresh');assert.equal(notice.hidden,true);
    const command={id:'new',action:'BUZZER_TEST',slot:null,status:'pending',createdAt:3};state.commands.unshift(command);
    await click('refresh');assert.equal(notice.hidden,false);assert.match(message.textContent,/Solicitud remota: Prueba breve de sonido.*Pendiente/);
    await click('dismiss-activity');await click('refresh');assert.equal(notice.hidden,true);
    command.status='executed';command.resultCode='OK';await click('refresh');assert.match(message.textContent,/Aplicada por el equipo/);
    await click('dismiss-activity');state.hardwareEvents.unshift({...button,id:'boot-2',slot:4});
    await click('refresh');assert.match(message.textContent,/Botón físico pulsado · Casilla 4/);assert.match(message.textContent,/No confirma una toma/);
    await click('dismiss-activity');await click('refresh');assert.equal(notice.hidden,true);assert.equal(posts.length,0);
  },{initial:{commands:[old],hardwareEvents:[button]}});
});

test('sound activity uses readable labels and keeps changed occurrences distinct from intake',async()=>{
  await fixture(async({root,state,click})=>{
    state.commands=[{id:'mute',action:'SILENCE_REMINDER',slot:1,status:'error',resultCode:'REMINDER_CHANGED',createdAt:1},
      {id:'absent',action:'SILENCE_REMINDER',slot:2,status:'error',resultCode:'NO_ACTIVE_REMINDER',createdAt:2}];
    state.hardwareEvents=[{id:'sound',kind:'BUZZER_CHANGED',slot:0,value:false,observedAt:3},
      {id:'silence',kind:'REMINDER_SILENCED',slot:1,value:true,observedAt:4}];
    await click('refresh');assert.match(root.textContent,/Apagar luz y silenciar aviso/);
    assert.match(root.textContent,/no silenciará el nuevo recordatorio/);assert.match(root.textContent,/Ya no hay un aviso activo/);
    assert.match(root.textContent,/Cambio de sonido informado/);assert.match(root.textContent,/Aviso silenciado/);
    assert.doesNotMatch(root.textContent,/Toma confirmada/);
  });
});

test('offline equipment leaves all action buttons disabled while inventory and activity stay readable',async()=>{
  await fixture(async({root,state,click,posts})=>{
    state.connection.status='offline';await click('refresh');
    for(const action of ['on','off','GET_STATUS','LED_TEST','test-on','test-off']){
      const buttons=root.querySelectorAll(`[data-control-action="${action}"]`);assert(buttons.length>0);
      assert([...buttons].every(button=>button.disabled));await click(action);
    }
    assert.equal(posts.length,0);assert.match(root.textContent,/Sin conexión reciente/);
  });
});

test('activity tracking baselines each equipment and deduplicates received events rather than device timestamps',()=>{
  const track=createDeviceActivityTracker(),state=sample();
  const event={id:'boot-7',kind:'SENSOR_CHANGED',slot:3,value:true,stockApplied:true,observedAt:1};
  assert.deepEqual(track(state),[]);state.hardwareEvents=[event];assert.match(track(state)[0],/Retiro estimado de una unidad · Casilla 3/);
  assert.deepEqual(track(state),[]);
  assert.deepEqual(track({...state,deviceId:'b'.repeat(24)}),[]);
  assert.deepEqual(track(state),[]);
});
