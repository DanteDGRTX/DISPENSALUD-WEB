import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Window} from 'happy-dom';
import {SpringWorkspace} from '../frontend/spring.js';

const html = `<section><button type="button" data-spring-refresh>Actualizar</button>
  <details open><form data-spring-path="patients">
    <input name="id" value="patient-1"><input name="revision" value="1">
    <input name="nombre" value="FICTICIO"><button type="submit">Guardar</button>
  </form></details><p>Respuesta del servicio</p></section>`;
const tick = () => new Promise(resolve=>setTimeout(resolve,0));
async function idle(client) {
  for(let i=0;i<50;i++){await tick();if(!client.busy)return;}
  assert.fail('The client remained busy after the request settled.');
}

test('MVC DOM actions load, submit and refresh using the active Bearer without cookies',async()=>{
  const window = new Window(), saved={document:globalThis.document,FormData:globalThis.FormData,fetch:globalThis.fetch};
  const auth={currentUser:{uid:'accountA',emailVerified:true,getIdToken:async()=>'test-token'}};
  const requests=[], root=window.document.createElement('main');
  window.document.body.append(root);
  const client=new SpringWorkspace(auth,'accountA');
  try{
    globalThis.document=window.document;globalThis.FormData=window.FormData;
    globalThis.fetch=async(url,options)=>{
      requests.push({url,options});
      return {status:200,headers:{get:()=> 'text/html'},text:async()=>html};
    };
    client.mount(root);await idle(client);
    assert.equal(root.getAttribute('aria-busy'),'false');
    assert.match(root.textContent,/Respuesta del servicio/);
    const input=root.querySelector('[name="nombre"]');input.value='FICTICIO EDITADO';
    input.dispatchEvent(new window.Event('input',{bubbles:true}));
    root.querySelector('form').dispatchEvent(new window.Event('submit',{bubbles:true,cancelable:true}));
    await idle(client);
    assert.equal(requests[1].url,'/api/spring/patients');
    assert.equal(requests[1].options.body.get('nombre'),'FICTICIO EDITADO');
    root.querySelector('[data-spring-refresh]').dispatchEvent(new window.Event('click',{bubbles:true}));
    await idle(client);
    root.querySelector('details').open=false;client.remoteChanged();await idle(client);
    assert.equal(requests.length,4);
    for(const {options} of requests){
      assert.equal(options.headers.Authorization,'Bearer test-token');
      assert.equal(options.credentials,'omit');
    }
    assert([...root.querySelectorAll('button,input')].every(node=>!node.disabled));
  }finally{
    client.close();Object.assign(globalThis,saved);window.close();
  }
});

test('a patient refresh arriving after opening a confirmation preserves that action and restores controls',async()=>{
  const window=new Window(),saved={document:globalThis.document,FormData:globalThis.FormData,fetch:globalThis.fetch};
  Object.assign(globalThis,{document:window.document,FormData:window.FormData});
  const root=document.createElement('main');document.body.append(root);
  const markup='<details><summary>Dar de baja</summary><form data-spring-path="patients/delete"><input type="checkbox" required><button>Confirmar baja</button></form></details>';
  let resolveRefresh,count=0;const client=new SpringWorkspace({currentUser:{uid:'a',emailVerified:true,getIdToken:async()=>'test-token'}},'a');
  globalThis.fetch=async()=>{count++;if(count===1)return {status:200,headers:{get:()=> 'text/html'},text:async()=>markup};return new Promise(resolve=>{resolveRefresh=resolve;});};
  try{
    client.mount(root);await idle(client);client.remoteChanged();await tick();
    const confirmation=root.querySelector('details'),checkbox=root.querySelector('input');
    root.querySelector('summary').dispatchEvent(new window.Event('click',{bubbles:true}));confirmation.open=true;
    resolveRefresh({status:200,headers:{get:()=> 'text/html'},text:async()=>markup});await idle(client);
    assert.equal(root.querySelector('details'),confirmation);assert(confirmation.open);assert.equal(checkbox.disabled,false);
    assert.match(root.textContent,/Tu acción se conserva/);
    client.remoteChanged();await tick();assert.equal(count,2,'An open confirmation must not be replaced by another automatic fetch');
  }finally{client.close();Object.assign(globalThis,saved);await window.happyDOM.close();}
});

test('unexpected asynchronous MVC errors are visible and cannot overwrite a revoked workspace',async()=>{
  const window=new Window(), saved=globalThis.document;
  const root=window.document.createElement('main');window.document.body.append(root);
  const client=new SpringWorkspace({currentUser:{uid:'accountA',emailVerified:true}},'accountA');
  client.root=root;
  client.load=async()=>{throw Error('Fallo de operación: borrador conservado');};
  try{
    globalThis.document=window.document;
    client.requestLoad();await tick();
    assert.match(root.querySelector('[role="alert"]').textContent,/borrador conservado/);
    client.active=false;root.textContent='Espacio de la nueva cuenta';
    client.requestLoad();await tick();
    assert.equal(root.textContent,'Espacio de la nueva cuenta');
  }finally{
    client.close();globalThis.document=saved;window.close();
  }
});

for(const outcome of ['success','network failure'])test(`MVC remount during an in-flight mutation restores the live controls after ${outcome}`,async()=>{
  const window=new Window(),saved={document:globalThis.document,FormData:globalThis.FormData,fetch:globalThis.fetch};
  const root=window.document.createElement('main');window.document.body.append(root);
  const auth={currentUser:{uid:'accountA',emailVerified:true,getIdToken:async()=>'test-token'}};
  const client=new SpringWorkspace(auth,'accountA');
  let resolveRequest,rejectRequest,requests=0;
  try{
    globalThis.document=window.document;globalThis.FormData=window.FormData;
    globalThis.fetch=async()=>{
      requests++;
      if(requests===1)return {status:200,headers:{get:()=> 'text/html'},text:async()=>html};
      return new Promise((resolve,reject)=>{resolveRequest=resolve;rejectRequest=reject;});
    };
    client.mount(root);await idle(client);
    const input=root.querySelector('[name="nombre"]');input.value='Borrador que debe sobrevivir';
    input.dispatchEvent(new window.Event('input',{bubbles:true}));
    root.querySelector('form').dispatchEvent(new window.Event('submit',{bubbles:true,cancelable:true}));
    for(let i=0;i<20&&!resolveRequest;i++)await tick();
    assert.equal(typeof resolveRequest,'function');
    const live=window.document.createElement('main');window.document.body.append(live);
    client.mount(live);root.remove();
    assert.equal(live.querySelector('[name="nombre"]').value,'Borrador que debe sobrevivir');
    if(outcome==='success')resolveRequest({status:200,headers:{get:()=> 'text/html'},text:async()=>html.replace('Respuesta del servicio','Mutación confirmada')});
    else rejectRequest(new TypeError('Network unavailable'));
    await idle(client);
    assert.equal(requests,2,'Remounting must never resend a mutation');
    assert.equal(live.getAttribute('aria-busy'),'false');
    assert([...live.querySelectorAll('button,input')].every(node=>!node.disabled));
    if(outcome==='success')assert.match(live.textContent,/Mutación confirmada/);
    else {
      assert.equal(live.querySelector('[name="nombre"]').value,'Borrador que debe sobrevivir');
      assert.match(live.querySelector('[role="alert"]').textContent,/borrador se conserva/);
    }
  }finally{client.close();Object.assign(globalThis,saved);window.close();}
});
