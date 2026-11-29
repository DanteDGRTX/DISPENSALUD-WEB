// Browser + Django + real Firestore emulator. Does not simulate physical validation.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {homedir} from 'node:os';
import {chromium,expect} from '@playwright/test';
import {initializeApp,deleteApp} from 'firebase/app';
import {getAuth,connectAuthEmulator,createUserWithEmailAndPassword,sendEmailVerification,applyActionCode,reload} from 'firebase/auth';
import {getFirestore,connectFirestoreEmulator,collection,getDocsFromServer} from 'firebase/firestore';
import {AccountRepository} from '../frontend/repository.js';
import {limaDay} from '../frontend/contract.js';
import {freePorts,stopOwned} from '../../scripts/course-services.mjs';
import {pythonExecutable,browserOptions} from '../../scripts/test-platform.mjs';

test('four-slot web/API/Firestore sync, event deduplication and account isolation',{timeout:180000},async()=>{
  assert.equal(process.env.GCLOUD_PROJECT,'demo-dispensalud-web');
  await freePorts([8007]);
  const output=resolve(homedir(),'.codex/artifacts/dispensalud-device-tests');await mkdir(output,{recursive:true});
  const base='http://127.0.0.1:8007',password='Fictitious-only-2026!';
  const apps=[];let django,browser,logs='';
  const account=async()=>{
    const app=initializeApp({projectId:'demo-dispensalud-web',apiKey:'demo-key'},crypto.randomUUID());apps.push(app);
    const auth=getAuth(app);connectAuthEmulator(auth,'http://127.0.0.1:9098',{disableWarnings:true});
    const email='hardware-'+crypto.randomUUID()+'@example.test';
    const {user}=await createUserWithEmailAndPassword(auth,email,password);await sendEmailVerification(user);
    const codes=await (await fetch('http://127.0.0.1:9098/emulator/v1/projects/demo-dispensalud-web/oobCodes')).json();
    await applyActionCode(auth,codes.oobCodes.find(c=>c.email===email).oobCode);await reload(user);
    const db=getFirestore(app);connectFirestoreEmulator(db,'127.0.0.1',8089);
    return {email,uid:user.uid,token:await user.getIdToken(true),db,repo:new AccountRepository(db,user.uid)};
  };
  const request=(token,path='',method='GET',body)=>fetch(base+'/api/devices/v1/'+path,{method,
    headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});
  const json=async(response,status=200)=>{assert.equal(response.status,status,await response.clone().text());return response.json();};
  try{
    django=spawn(pythonExecutable(),['manage.py','runserver','127.0.0.1:8007','--noreload'],{windowsHide:true,
      env:{...process.env,DJANGO_DEBUG:'1',DISPENSALUD_FIREBASE_EMULATORS:'1',DISPENSALUD_DEVICES_ENABLED:'1',DISPENSALUD_SPRING_URL:'',DJANGO_DATA_DIR:output}});
    django.stdout.on('data',chunk=>logs+=chunk);django.stderr.on('data',chunk=>logs+=chunk);
    let ready=false;for(let n=0;n<100;n++){try{if((await fetch(base+'/salud/')).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,100));}
    assert.ok(ready,'Django start failed: '+logs);
    const a=await account(),b=await account(),pid=crypto.randomUUID(),tid=crypto.randomUUID();
    await a.repo.save('patients',pid,{nombre:'Persona ficticia',edad:65,contactoEmergencia:'Contacto ficticio',foto:null,notas:''});
    await a.repo.save('treatments',tid,{patientId:pid,medicamento:'MUESTRA SIN MEDICAMENTO',dosis:'Prueba sin contenido',horarios:['00:00','12:00','23:59'],compartimento:1,fechaInicio:limaDay(Date.now())-1,fechaFin:null,activo:true,scheduleRevision:0});
    assert.equal((await fetch(base+'/api/devices/v1/')).status,401);
    const created=await json(await request(a.token,'','POST',{name:'Equipo ficticio de Luis'}));
    let d=await json(await request(a.token,created.id+'/'));
    const slots=d.slots.map(s=>({slot:s.slot,treatmentId:s.slot===1?tid:null,stock:5,threshold:1,units:1,decrementOnAccess:s.slot===1}));
    d=await json(await request(a.token,created.id+'/','PUT',{revision:d.revision,slots}));
    assert.equal((await request(b.token,created.id+'/')).status,403);
    assert.equal((await request('incorrect-key',created.id+'/plan/')).status,401);
    const plan=await json(await request(created.secret,created.id+'/plan/'));
    assert.ok(plan.validUntil>Date.now());assert.ok(plan.occurrences.length>0);
    const occurrence=plan.occurrences.filter(o=>o.at<=Date.now()).at(-1);assert.ok(occurrence);
    const manual=collection(a.db,'users',a.uid,'doseEvents'),before=await getDocsFromServer(manual);
    const event={id:occurrence.id+'-ACCESS',occurrenceId:occurrence.id,slot:1,kind:'ACCESS',observedAt:Date.now(),uptimeMs:1000,bootId:'1234567890abcdef'};
    assert.equal((await json(await request(created.secret,created.id+'/events/','POST',event))).duplicate,false);
    assert.equal((await json(await request(created.secret,created.id+'/events/','POST',event))).duplicate,true);
    d=await json(await request(a.token,created.id+'/'));assert.equal(d.slots[0].stock,4);
    assert.equal((await getDocsFromServer(manual)).size,before.size);
    // Explicit API participant: no claim about an actual ESP32 or pill ingestion.
    const handSlots=d.slots.map(s=>({...s,units:1,threshold:3,stockMode:'HAND_ACCESS'}));
    d=await json(await request(a.token,created.id+'/','PUT',{revision:d.revision,slots:handSlots}));
    const report={protocol:2,firmware:'2.1.0-hand-stock',capabilities:['SET_LED','GET_STATUS','LED_TEST','TEST_MODE','HARDWARE_EVENTS','HAND_ACCESS_ESTIMATE'],bootId:'1234567890abcdef',sessionId:'abcdef1234567890',reportSequence:1,uptimeMs:1000,acks:[],hardwareEvents:[],
      state:{leds:[false,false,false,false],sensors:[false,false,false,false],buttons:[false,false,false,false],reminderActive:[false,false,false,false],ledOrigins:['IDLE','IDLE','IDLE','IDLE'],testModeUntil:null,telemetryError:null}};
    const hardware=(sequence,value)=>({id:report.bootId+'-'+sequence,bootId:report.bootId,sequence,kind:'SENSOR_CHANGED',slot:1,value,source:'IDLE',observedAt:Date.now(),uptimeMs:1000+sequence});
    report.hardwareEvents=[hardware(1,false),hardware(2,true)];
    await json(await request(created.secret,created.id+'/exchange/','POST',report));
    report.reportSequence=2;
    await Promise.all([1,2].map(()=>request(created.secret,created.id+'/exchange/','POST',report).then(r=>json(r))));
    d=await json(await request(a.token,created.id+'/'));assert.equal(d.slots[0].stock,3);
    // An older client must preserve the family's policy instead of resetting it.
    const oldSlots=d.slots.map(({stockMode,...s})=>s);
    d=await json(await request(a.token,created.id+'/','PUT',{revision:d.revision,slots:oldSlots}));
    assert.equal(d.slots[0].stockMode,'HAND_ACCESS');
    assert.equal((await getDocsFromServer(manual)).size,before.size);
    const control=await json(await request(a.token,created.id+'/control/'));
    assert.equal(control.inventory[0].stock,3);assert(control.inventory[0].handAccessSupported);
    const alerts=await getDocsFromServer(collection(a.db,'users',a.uid,'alerts'));assert.equal(alerts.size,1);assert.equal(alerts.docs[0].data().body.tipo,'STOCK_BAJO');
    browser=await chromium.launch(browserOptions());const page=await browser.newPage({viewport:{width:1440,height:1000}});
    const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.goto(base+'/ingresar/');await page.getByLabel('Correo electrónico',{exact:true}).fill(a.email);
    await page.getByLabel('Contraseña',{exact:true}).fill(password);await page.getByRole('button',{name:'Entrar a mi espacio →',exact:true}).click();
    await expect(page.getByRole('heading',{name:'Cuidar empieza aquí.',exact:true})).toBeVisible();
    await page.goto(base+'/equipo/');
    await page.locator('[data-device]').click();await expect(page.locator('#device-slots fieldset')).toHaveCount(4);
    await expect(page.locator('[data-control-slot]')).toHaveCount(4);
    await expect(page.locator('[data-control-slot="1"] .slot-balance')).toContainText('3');
    await expect(page.locator('[data-picture-slot]')).toHaveCount(4);
    await page.locator('[data-picture-slot="1"]').click();
    await expect(page.locator('[data-control-slot="1"]')).toContainText('Última solicitud: Encender');
    await expect(page.locator('[data-control-slot="1"]')).toContainText('equipo informa apagada');
    await expect(page.locator('[data-picture-led="1"]')).toHaveAttribute('data-output','off');
    await expect(page.locator('[data-picture-slot="1"]')).toHaveAttribute('data-pending','true');
    await expect(page.getByRole('heading',{name:'Actividad reciente del equipo'})).toBeVisible();
    await expect(page.locator('[data-devices-root]')).toContainText('Acceso detectado');
    await page.screenshot({path:resolve(output,'web-desktop.png'),fullPage:true});
    await page.setViewportSize({width:390,height:844});
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),'Mobile layout overflows');
    for(const width of [390,320]){
      await page.setViewportSize({width,height:844});
      const boxes=await page.locator('[data-picture-slot]').evaluateAll(buttons=>buttons.map(button=>{const r=button.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width,height:r.height};}));
      assert(boxes.every(box=>box.width>=24&&box.height>=24));
      for(let i=0;i<boxes.length;i++)for(let j=i+1;j<boxes.length;j++)assert(boxes[i].right<=boxes[j].left||boxes[j].right<=boxes[i].left||boxes[i].bottom<=boxes[j].top||boxes[j].bottom<=boxes[i].top,'Picture controls must not overlap on narrow screens');
    }
    await page.setViewportSize({width:390,height:844});
    await page.screenshot({path:resolve(output,'web-mobile.png'),fullPage:true});
    await page.goto(base+'/');await expect(page.locator('.hero-product-img')).toHaveAttribute('src',/pillbox-transparent.png/);
    const galleryImage=page.locator('[data-gallery-control] img');await expect(galleryImage).toHaveAttribute('src',/pastillero-control.png$/);
    await galleryImage.scrollIntoViewIfNeeded();await expect.poll(()=>galleryImage.evaluate(image=>image.complete&&image.naturalWidth>0)).toBe(true);
    await expect(page.locator('[data-gallery-control]')).toHaveAttribute('href','/equipo/');
    assert(!await page.locator('a[href*="four-slots.svg"],img[src*="four-slots.svg"]').count());
    await page.screenshot({path:resolve(output,'home-mobile.png'),fullPage:true});
    await page.locator('[data-gallery-control]').click();await expect(page).toHaveURL(base+'/equipo/');
    await expect(page.locator('[data-picture-slot]')).toHaveCount(4);
    assert.deepEqual(errors,[]);
    await writeFile(resolve(output,'integration-result.json'),JSON.stringify({passed:true,environment:'local Auth/Firestore emulators',physicalHardwareTested:false,productionChanged:false,eventDeduplication:true,stockAfterDuplicate:4,manualDoseEventsUnchanged:true,mobileWidth:390},null,2));
  }finally{await browser?.close();await stopOwned(django);await Promise.all(apps.map(app=>deleteApp(app)));}
});
