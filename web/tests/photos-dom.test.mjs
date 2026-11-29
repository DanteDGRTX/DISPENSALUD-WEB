import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Window} from 'happy-dom';
import {PhotoClient} from '../frontend/photos.js';

async function fixture(run){
  const window=new Window({url:'https://www.dispensalud.site/pacientes/'}),saved={window:globalThis.window,document:globalThis.document,fetch:globalThis.fetch};
  Object.assign(globalThis,{window,document:window.document});
  const uid='test-owner',client=new PhotoClient({currentUser:{uid,emailVerified:true,getIdToken:async()=>'isolated-token'}},uid);
  const root=document.createElement('main');root.innerHTML='<span data-photo-subject="patient:test-person">TP</span>';document.body.append(root);
  try{await run({client,root});}finally{client.close();Object.assign(globalThis,saved);await window.happyDOM.close();}
}
const photo=id=>({subject:'patient:test-person',photoId:id,reference:'private-photo:v1:'+id});
test('private photos shared by another client appear on refresh and deletion restores initials',async()=>{
  await fixture(async({client,root})=>{
    let photos=[];const requests=[];
    globalThis.fetch=async(url,options)=>{requests.push({url,options});return {ok:true,json:async()=>({photos}),blob:async()=>new Blob(['fictitious-image'],{type:'image/jpeg'})};};
    await client.hydrate(root,true);assert.equal(root.querySelector('img'),null);
    photos=[photo('a'.repeat(32))];await client.hydrate(root,true);assert.match(root.querySelector('img').src,/^blob:/);
    photos=[];await client.hydrate(root,true);assert.equal(root.querySelector('img'),null);assert.equal(root.querySelector('[data-photo-subject]').textContent,'TP');
    assert(requests.every(r=>r.options.headers.Authorization==='Bearer isolated-token'&&r.options.credentials==='omit'));
  });
});
test('photo outages stay visible, can recover, and account changes prevent hydration',async()=>{
  await fixture(async({client,root})=>{
    globalThis.fetch=async()=>{throw Error('Unavailable');};await client.hydrate(root,true);assert.match(root.textContent,/No pudimos actualizar las fotos/);
    globalThis.fetch=async()=>({ok:true,json:async()=>({photos:[]})});await client.hydrate(root,true);assert(root.querySelector('[data-photo-sync-status]').hidden);
    client.auth.currentUser.uid='other';let calls=0;globalThis.fetch=async()=>{calls++;throw Error('must not fetch');};await client.hydrate(root,true);assert.equal(calls,0);
  });
});
test('an index started before an editor response cannot overwrite the newer photo',async()=>{
  await fixture(async({client})=>{
    let resolve;globalThis.fetch=()=>new Promise(r=>{resolve=r;});const pending=client.index(true);
    await new Promise(r=>setTimeout(r,0));const newer=photo('b'.repeat(32));client.metadataVersion++;client.metadata.set(newer.subject,newer);
    resolve({ok:true,json:async()=>({photos:[]})});await pending;assert.equal(client.metadata.get(newer.subject).photoId,newer.photoId);
  });
});
