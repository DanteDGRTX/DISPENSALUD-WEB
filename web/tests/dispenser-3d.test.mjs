import {test} from 'node:test';
import assert from 'node:assert/strict';
import {Window} from 'happy-dom';
import * as THREE from 'three';
import {createDispenserModel} from '../frontend/dispenser-3d.js';

test('3D raycasting sends the selected slot only when enabled and cleans up rendering',async()=>{
  const window=new Window(),saved={window:globalThis.window,document:globalThis.document};Object.assign(globalThis,{window,document:window.document});
  window.HTMLCanvasElement.prototype.getContext=()=>({clearRect(){},fillText(){}});
  const host=document.createElement('div');document.body.append(host);Object.defineProperties(host,{clientWidth:{value:800},clientHeight:{value:490}});
  const canvas=document.createElement('canvas');canvas.getBoundingClientRect=()=>({left:0,top:0,width:800,height:490});
  let camera,scene,disposed=false,renders=0;const slots=[];
  const renderer={domElement:canvas,setPixelRatio(){},setSize(){},render(s,c){s.updateMatrixWorld(true);c.updateMatrixWorld(true);scene=s;camera=c;renders++;},dispose(){disposed=true;}};
  const model=createDispenserModel(host,slot=>slots.push(slot),()=>renderer);
  const pointer=(type,x,y)=>canvas.dispatchEvent(new window.PointerEvent(type,{clientX:x,clientY:y,button:0}));
  const click=slot=>{const meshes=[];scene.traverse(o=>{if(o.userData.slot===slot)meshes.push(o);});assert.equal(meshes.length,1);const p=meshes[0].getWorldPosition(new THREE.Vector3()).project(camera);const x=(p.x+1)*400,y=(1-p.y)*245;pointer('pointerdown',x,y);pointer('pointerup',x,y);};
  try{
    assert.equal(host.dataset.modelState,'ready');click(1);assert.deepEqual(slots,[]);
    model.update({enabled:true,leds:[false,true,false,true]});for(const slot of [1,2,3,4])click(slot);assert.deepEqual(slots,[1,2,3,4]);
    pointer('pointerdown',300,300);pointer('pointermove',360,300);pointer('pointerup',360,300);assert.equal(slots.length,4);assert(renders>2);
    canvas.dispatchEvent(new window.Event('webglcontextlost',{cancelable:true}));assert(canvas.hidden);assert.equal(host.dataset.modelState,'unavailable');
  }finally{model.dispose();assert(disposed);assert.equal(host.querySelector('canvas'),null);Object.assign(globalThis,saved);await window.happyDOM.close();}
});
