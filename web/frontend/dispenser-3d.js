import * as THREE from 'three';

// The model is a control surface. Only reported GPIO values illuminate its LEDs.
export function createDispenserModel(host,onSlot,rendererFactory=options=>new THREE.WebGLRenderer(options)){
  const renderer=rendererFactory({antialias:true,alpha:true,powerPreference:'low-power'});
  renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
  renderer.outputColorSpace=THREE.SRGBColorSpace;
  const canvas=renderer.domElement;canvas.setAttribute('aria-hidden','true');canvas.style.touchAction='pan-y';host.append(canvas);
  const scene=new THREE.Scene(),model=new THREE.Group();scene.add(model);
  const camera=new THREE.PerspectiveCamera(35,1,.1,40);camera.position.set(0,5.1,7.8);camera.lookAt(0,0,0);camera.zoom=1.22;
  scene.add(new THREE.HemisphereLight(0xd6f3ff,0x17334c,2.5));
  const light=new THREE.DirectionalLight(0xffffff,4);light.position.set(-3,7,5);scene.add(light);
  const fill=new THREE.DirectionalLight(0x30c9ff,2);fill.position.set(4,2,-4);scene.add(fill);
  const material=(color,extra={})=>new THREE.MeshStandardMaterial({color,roughness:.32,metalness:.15,...extra});
  const shell=material(0xe6eef1),blue=material(0x087db0),dark=material(0x071d2e),chrome=material(0x76a6be,{metalness:.65});
  const add=(geometry,mat,x=0,y=0,z=0)=>{const mesh=new THREE.Mesh(geometry,mat);mesh.position.set(x,y,z);model.add(mesh);return mesh;};
  add(new THREE.CylinderGeometry(1.96,1.88,1.35,80),shell,0,-.32);
  add(new THREE.CylinderGeometry(1.9,1.9,.11,80),dark,0,-1.03);
  add(new THREE.CylinderGeometry(1.82,1.82,.08,80),material(0xc3dbe5),0,.4);
  const ring=add(new THREE.TorusGeometry(1.91,.06,12,80),chrome,0,.69);ring.rotation.x=Math.PI/2;
  add(new THREE.CylinderGeometry(.24,.24,.45,32),blue,0,.62);
  add(new THREE.BoxGeometry(3.65,.44,.065),blue,0,.6);
  add(new THREE.BoxGeometry(.065,.44,3.65),blue,0,.6);
  const colors=[0x4ade80,0xff707c,0x45beff,0xffd45c],leds=[],buttons=[];
  const label=(text,color='#b8e6fa',size=128)=>{
    const surface=document.createElement('canvas');surface.width=512;surface.height=256;
    const context=surface.getContext('2d');context.clearRect(0,0,512,256);context.fillStyle=color;context.font=`bold ${size}px sans-serif`;context.textAlign='center';context.textBaseline='middle';context.fillText(text,256,128);
    const texture=new THREE.CanvasTexture(surface),sprite=new THREE.Sprite(new THREE.SpriteMaterial({map:texture,depthTest:false}));sprite.scale.set(.65,.325,1);model.add(sprite);return sprite;
  };
  for(let i=0;i<4;i++){
    const angle=Math.PI/4+i*Math.PI/2,x=Math.cos(angle),z=Math.sin(angle);
    const led=add(new THREE.SphereGeometry(.095,16,12),material(0x253b49,{emissive:0x000000}),x*1.18,.77,z*1.18);leds.push(led);
    const number=label(String(i+1),'#125174');number.scale.set(1,.5,1);number.position.set(x*1.43,.97,z*1.43);
    // Decorative tablets communicate the compartment shape, never its quantity.
    for(let j=0;j<3;j++){
      const pill=add(new THREE.CapsuleGeometry(.07,.16,4,8),material(j%2?0xcbd5e1:0xa4c5d8),x*(.65+j*.18),.48,z*.82+(j-1)*.16);pill.rotation.z=1.2+j*.5;
    }
    const a=(i-1.5)*.32,position=new THREE.Vector3(Math.sin(a)*1.97,-.48,Math.cos(a)*1.97),normal=new THREE.Vector3(position.x,0,position.z).normalize();
    const bezel=add(new THREE.CylinderGeometry(.185,.185,.05,32),chrome);bezel.position.copy(position);bezel.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0),normal);
    const button=add(new THREE.CylinderGeometry(.145,.145,.08,32),material(0x09283b,{emissive:0x073a51}));button.position.copy(position).addScaledVector(normal,.045);button.quaternion.copy(bezel.quaternion);button.userData.slot=i+1;buttons.push(button);
    const buttonLabel=label(String(i+1),'#125174');buttonLabel.scale.set(.48,.24,1);buttonLabel.position.copy(position).addScaledVector(normal,.12);buttonLabel.position.y-=.25;
  }
  const display=add(new THREE.BoxGeometry(1.65,.32,.055),dark,0,.04,1.94);display.rotation.x=-.07;
  const brand=label('DispenSalud','#4dccff',58);brand.scale.set(1.55,.27,1);brand.position.set(0,.05,2.0);
  const lid=add(new THREE.CylinderGeometry(1.89,1.89,.05,80),material(0xb4e8f9,{transparent:true,opacity:.12,depthWrite:false}),0,.84);lid.renderOrder=2;
  let active=true,enabled=false,drag=null;
  const raycaster=new THREE.Raycaster(),point=new THREE.Vector2();
  const render=()=>{if(active)renderer.render(scene,camera);};
  const resize=()=>{if(!active)return;const width=host.clientWidth||600,height=host.clientHeight||400;camera.aspect=width/height;camera.updateProjectionMatrix();renderer.setSize(width,height,false);render();};
  const observer=typeof ResizeObserver==='function'?new ResizeObserver(resize):null;observer?.observe(host);window.addEventListener('resize',resize);
  const down=event=>{if(event.button!==0)return;drag={x:event.clientX,y:event.clientY,rotation:model.rotation.y,moved:false};};
  const move=event=>{if(!drag)return;const dx=event.clientX-drag.x,dy=event.clientY-drag.y;if(Math.abs(dx)>7&&Math.abs(dx)>Math.abs(dy)){drag.moved=true;model.rotation.y=Math.max(-.8,Math.min(.8,drag.rotation+dx*.005));render();}};
  const up=event=>{const start=drag;drag=null;if(!start||start.moved||Math.hypot(event.clientX-start.x,event.clientY-start.y)>8||!enabled)return;const rect=canvas.getBoundingClientRect();point.set((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1);raycaster.setFromCamera(point,camera);const hit=raycaster.intersectObjects(buttons)[0];if(hit)onSlot(hit.object.userData.slot);};
  const cancel=()=>{drag=null;};
  const lost=event=>{event.preventDefault();host.dataset.modelState='unavailable';canvas.hidden=true;};
  canvas.addEventListener('pointerdown',down);canvas.addEventListener('pointermove',move);canvas.addEventListener('pointerup',up);canvas.addEventListener('pointercancel',cancel);canvas.addEventListener('webglcontextlost',lost);
  resize();host.dataset.modelState='ready';
  return {
    update(state){enabled=state.enabled;leds.forEach((led,i)=>{const on=state.leds?.[i]===true;led.material.color.setHex(on?colors[i]:0x253b49);led.material.emissive.setHex(on?colors[i]:0x000000);led.material.emissiveIntensity=on?1.3:0;});buttons.forEach(button=>{button.material.opacity=enabled?1:.5;button.material.transparent=!enabled;});render();},
    dispose(){active=false;observer?.disconnect();window.removeEventListener('resize',resize);canvas.removeEventListener('pointerdown',down);canvas.removeEventListener('pointermove',move);canvas.removeEventListener('pointerup',up);canvas.removeEventListener('pointercancel',cancel);canvas.removeEventListener('webglcontextlost',lost);const disposed=new Set();model.traverse(object=>{object.geometry?.dispose();if(object.material&&!disposed.has(object.material)){object.material.map?.dispose();object.material.dispose();disposed.add(object.material);}});renderer.dispose();canvas.remove();}
  };
}
