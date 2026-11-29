import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Window} from 'happy-dom';
import {mountDevices} from '../frontend/devices.js';

const tick=()=>new Promise(resolve=>setTimeout(resolve,0));
const id='a'.repeat(24);
const details=()=>({id,name:'Equipo de prueba',role:'owner',lastSeen:null,lowStock:[],members:{owner:'owner'},
  revision:1,slots:[1,2,3,4].map(slot=>({slot,treatmentId:null,stock:5,units:1,threshold:2,decrementOnAccess:false})),
  patients:[],treatments:[],events:[{slot:1,kind:'ACCESS',observedAt:1000,receivedAt:1000,stockApplied:false}]});

async function fixture(run,fetcher){
  const window=new Window({url:'https://www.dispensalud.site/equipo/'});
  const saved={window:globalThis.window,document:globalThis.document,fetch:globalThis.fetch,FormData:globalThis.FormData};
  Object.assign(globalThis,{window,document:window.document,FormData:window.FormData});
  const requests=[];
  globalThis.fetch=async(url,options)=>{requests.push({url,options});return fetcher?fetcher(url,options):
    {ok:true,json:async()=>url.endsWith(id+'/')?details():{devices:[details()]}};};
  const root=window.document.createElement('main');window.document.body.append(root);
  const controller=mountDevices(root,{uid:'owner',getIdToken:async()=>'test-user-token'});
  try{await tick();await run({root,controller,requests,window});}
  finally{controller.close();Object.assign(globalThis,saved);await window.happyDOM.close();}
}

test('device UI loads four slots and keeps detected access separate from manual intake',async()=>{
  await fixture(async({root,requests})=>{
    await root.onclick({target:root.querySelector('[data-device]')});
    assert.equal(root.querySelectorAll('fieldset').length,4);
    assert.match(root.textContent,/Acceso detectado/);
    assert.match(root.textContent,/porcentaje no se mide/);
    assert.equal(root.querySelectorAll('[name^=auto]:checked').length,0);
    assert.ok(requests.every(({options})=>options.credentials==='omit'&&options.headers.Authorization==='Bearer test-user-token'));
    assert.ok(requests.every(({url})=>!url.includes('test-user-token')));
  });
});
test('device assignment draft survives attempted refresh and can block navigation',async()=>{
  await fixture(async({root,controller,window})=>{
    await root.onclick({target:root.querySelector('[data-device]')});
    root.querySelector('[name=stock1]').value='13';root.oninput();
    await root.onclick({target:root.querySelector('#device-refresh')});
    assert.equal(root.querySelector('[name=stock1]').value,'13');
    window.confirm=()=>false;assert.equal(controller.canLeave(),false);
    assert.match(root.querySelector('[role=status]').textContent,/Guarda primero/);
  });
});
test('unpublished API returns an actionable error without crashing the workspace',async()=>{
  await fixture(async({root})=>{
    assert.match(root.querySelector('[role=status]').textContent,/aún no está disponible/);
    assert.ok(root.querySelector('#device-refresh'));
  },async()=>({ok:false,json:async()=>{throw Error('html 404');}}));
});
test('closing the device workspace removes its credentials and form handlers',async()=>{
  await fixture(async({root,controller})=>{
    root.querySelector('#device-secret').textContent='private-test-credential';
    controller.close();assert.equal(root.textContent,'');assert.equal(root.onclick,null);assert.equal(root.onsubmit,null);
  });
});

test('an unlinked pillbox shows the exact product picture with four disabled controls and no invented connection',async()=>{
  await fixture(async({root,requests})=>{
    assert.equal(root.querySelectorAll('[data-picture-slot]').length,4);
    assert([...root.querySelectorAll('[data-picture-slot]')].every(button=>button.disabled));
    assert.match(root.textContent,/Primero vincula o selecciona tu equipo/);
    assert.equal(root.querySelector('.dispenser-picture').dataset.pictureState,'unlinked');
    assert(!requests.some(r=>r.url.includes('/commands/')));
  },async()=>({ok:true,json:async()=>({devices:[]})}));
});
