// Explicit API client represents an ESP32 protocol participant, never a circuit.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {homedir} from 'node:os';
import {chromium,expect} from '@playwright/test';
import {initializeApp,deleteApp} from 'firebase/app';
import {getAuth,connectAuthEmulator,createUserWithEmailAndPassword,sendEmailVerification,applyActionCode,reload,signInWithEmailAndPassword} from 'firebase/auth';
import {getFirestore,connectFirestoreEmulator,doc,getDoc,setDoc} from 'firebase/firestore';
import {firebaseConfig} from '../frontend/firebase-config.js';
import {freePorts,stopOwned} from '../../scripts/course-services.mjs';
import {pythonExecutable,browserOptions} from '../../scripts/test-platform.mjs';

test('hardware control: real API persistence, concurrent commands, permissions, expiry and browser confirmation',{timeout:240000},async()=>{
  const args=process.argv.slice(2),production=args.includes('--production');
  const output=resolve(homedir(),'.codex/artifacts/dispensalud-control-'+(production?'production':'local'),new Date().toISOString().replaceAll(/[:.]/g,'-'));
  await mkdir(output,{recursive:true});
  const base=production?'https://www.dispensalud.site':'http://127.0.0.1:8008';
  let fixture,server,browser,logs='';const apps=[],checks=[];
  const account=async index=>{
    const config=production?firebaseConfig:{projectId:'demo-dispensalud-web',apiKey:'demo-key'};
    const app=initializeApp(config,crypto.randomUUID());apps.push(app);const auth=getAuth(app);
    if(!production)connectAuthEmulator(auth,'http://127.0.0.1:9098',{disableWarnings:true});
    const email=production?fixture.accounts[index].email:'control-'+crypto.randomUUID()+'@example.test';
    const password=production?fixture.accounts[index].password:'Fictitious-control-only-2026!';
    const {user}=production?await signInWithEmailAndPassword(auth,email,password):await createUserWithEmailAndPassword(auth,email,password);
    if(!production){
      await sendEmailVerification(user);const codes=await (await fetch('http://127.0.0.1:9098/emulator/v1/projects/demo-dispensalud-web/oobCodes')).json();
      await applyActionCode(auth,codes.oobCodes.find(c=>c.email===email).oobCode);await reload(user);
    }else{assert.equal(user.uid,fixture.accounts[index].uid);assert(user.emailVerified);}
    const db=getFirestore(app);if(!production)connectFirestoreEmulator(db,'127.0.0.1',8089);
    return {uid:user.uid,token:await user.getIdToken(true),email,password,db};
  };
  const request=(token,path='',method='GET',body)=>fetch(base+'/api/devices/v1/'+path,{method,headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined});
  const json=async(response,status=200)=>{assert.equal(response.status,status,await response.clone().text());return response.json();};
  const id=()=>crypto.randomUUID().replaceAll('-','');
  try{
    if(production){
      assert(args.includes('--fixture'));fixture=JSON.parse(await readFile(resolve(args[args.indexOf('--fixture')+1]),'utf8'));
      assert.equal(fixture.base,base);assert.equal(fixture.projectId,'dispensalud-130f5');
      assert(fixture.accounts.every(a=>a.created&&a.uid.startsWith('at-')&&a.email.endsWith('@example.test')));
      assert(!process.env.FIRESTORE_EMULATOR_HOST&&!process.env.FIREBASE_AUTH_EMULATOR_HOST);
    }else{
      assert.equal(process.env.GCLOUD_PROJECT,'demo-dispensalud-web');await freePorts([8008]);
      server=spawn(pythonExecutable(),['manage.py','runserver','127.0.0.1:8008','--noreload'],{windowsHide:true,
        env:{...process.env,DJANGO_DEBUG:'1',DISPENSALUD_FIREBASE_EMULATORS:'1',DISPENSALUD_DEVICES_ENABLED:'1',DISPENSALUD_SPRING_URL:'',DJANGO_DATA_DIR:output}});
      server.stdout.on('data',chunk=>logs+=chunk);server.stderr.on('data',chunk=>logs+=chunk);
      let ready=false;for(let n=0;n<100;n++){try{if((await fetch(base+'/salud/')).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,100));}
      assert(ready,'Django failed to start: '+logs);
    }
    const a=await account(0),b=await account(1);
    const device=await json(await request(a.token,'','POST',{name:'FICTICIO · Control '+id().slice(0,8)}));
    const path=device.id+'/';
    assert.equal((await fetch(base+'/api/devices/v1/'+path+'control/')).status,401);
    assert.equal((await request(b.token,path+'control/')).status,403);
    assert.equal((await request('wrong-secret',path+'exchange/','POST',{})).status,400);
    const command=(body,token=a.token)=>request(token,path+'commands/','POST',body);
    const set=(slot,on,extra={})=>({requestId:id(),action:'SET_LED',slot,parameters:{on,durationMs:30000},...extra});
    assert.equal((await command(set(1,true))).status,409);
    assert.equal((await json(await request(device.secret,path+'plan/'))).schema,1);
    checks.push('Legacy firmware keeps v1 plan and truthfully reports unsupported control');
    const state={leds:[false,false,false,false],sensors:[false,null,false,false],buttons:[false,false,false,false],reminderActive:[false,false,false,false],ledOrigins:['IDLE','IDLE','IDLE','IDLE'],testModeUntil:null,telemetryError:null};
    const report={protocol:2,firmware:'2.0.0-control',capabilities:['SET_LED','GET_STATUS','LED_TEST','TEST_MODE','HARDWARE_EVENTS'],bootId:'1234567890abcdef',sessionId:id().slice(0,16),reportSequence:1,uptimeMs:1000,state,acks:[],hardwareEvents:[]};
    const exchange=async changes=>{Object.assign(report,changes);return json(await request(device.secret,path+'exchange/','POST',report));};
    await exchange({});
    assert.equal((await request('wrong-secret',path+'exchange/','POST',report)).status,401);
    await assert.rejects(getDoc(doc(a.db,'pillboxes',device.id,'runtime','control')),e=>e.code==='permission-denied');
    await assert.rejects(setDoc(doc(a.db,'pillboxes',device.id,'runtime','unauthorized-probe'),{probe:true}),e=>e.code==='permission-denied');
    const invitation=await json(await request(a.token,path+'invitations/','POST',{role:'viewer'}));
    await json(await request(b.token,'accept/','POST',{invitation:invitation.invitation}));
    assert.equal((await command(set(1,true),b.token)).status,403);
    await json(await request(b.token,path+'control/'));
    await json(await request(a.token,path+'remove-member/','POST',{memberUid:b.uid}));
    const caregiver=await json(await request(a.token,path+'invitations/','POST',{role:'caregiver'}));
    await json(await request(b.token,'accept/','POST',{invitation:caregiver.invitation}));
    checks.push('Firebase bearer/member permissions, viewer read-only, individual device key and direct Firestore denial');
    browser=await chromium.launch(browserOptions());const page=await browser.newPage({viewport:{width:390,height:844}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
    await page.goto(base+'/ingresar/');await page.getByLabel('Correo electrónico',{exact:true}).fill(a.email);await page.getByLabel('Contraseña',{exact:true}).fill(a.password);
    await page.getByRole('button',{name:'Entrar a mi espacio →',exact:true}).click();await expect(page.getByRole('heading',{name:'Cuidar empieza aquí.',exact:true})).toBeVisible();
    await page.goto(base+'/equipo/control/?equipo='+device.id);await expect(page.locator('[data-control-slot]')).toHaveCount(4);
    await page.getByRole('button',{name:'Encender LED 1',exact:true}).click();
    await expect(page.locator('[data-control-slot="1"]')).toContainText('Última solicitud: Encender');
    await expect(page.locator('[data-control-slot="1"]')).toContainText('equipo informa apagada');
    let control=await json(await request(a.token,path+'control/'));const first=control.commands[0];assert.equal(first.status,'pending');
    assert.equal((await command({requestId:first.id,action:'SET_LED',slot:1,parameters:{on:true,durationMs:30000},expiresInMs:45000})).status,200);
    assert.equal((await command({requestId:first.id,action:'SET_LED',slot:1,parameters:{on:false}})).status,409);
    const concurrent=await Promise.all([command(set(1,false)),command(set(1,true),b.token)]);
    const commands=await Promise.all(concurrent.map(r=>json(r)));assert.notEqual(commands[0].command.sequence,commands[1].command.sequence);
    const latest=commands.map(c=>c.command).sort((a,b)=>a.sequence-b.sequence).at(-1);
    await Promise.all([2,3,4].map(slot=>command(set(slot,true)).then(r=>json(r))));
    let offered=await exchange({reportSequence:2});
    assert.equal(offered.commands.length,4);assert(offered.commands.every((c,i,all)=>!i||c.sequence>all[i-1].sequence));
    assert(offered.commands.some(c=>c.id===latest.id));assert(!offered.commands.some(c=>c.id===first.id));
    report.state.leds[0]=latest.parameters.on;for(const slot of [2,3,4])report.state.leds[slot-1]=true;
    const acks=offered.commands.map(c=>({id:c.id,sequence:c.sequence,status:'executed',code:'OK'}));
    await exchange({reportSequence:3,acks});await exchange({reportSequence:4,acks});
    const old=structuredClone(report.state);old.leds=[false,false,false,false];
    assert.equal((await exchange({reportSequence:2,state:old,acks:[]})).reportAccepted,false);
    control=await json(await request(a.token,path+'control/'));assert.equal(control.reported.leds[1],true);
    report.state=control.reported;const {leds,sensors,buttons,reminderActive,ledOrigins,testModeUntil,telemetryError}=report.state;
    report.state={leds,sensors,buttons,reminderActive,ledOrigins,testModeUntil,telemetryError};
    await page.getByRole('button',{name:'Actualizar estado',exact:true}).click();await expect(page.locator('[data-control-slot="2"]')).toContainText('equipo informa encendida');
    assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await expect(page.getByRole('button',{name:'Actualizar estado',exact:true})).toBeEnabled();
    await page.screenshot({path:resolve(output,'control-mobile.png'),fullPage:true});
    checks.push('Four LEDs, real browser pending versus reported state, concurrent owner/caregiver commands, idempotency, ordered delivery and lost ACK replay');
    const stockBefore=(await json(await request(a.token,path))).slots.map(s=>s.stock);
    const events=[{id:report.bootId+'-1',bootId:report.bootId,sequence:1,kind:'BUTTON_PRESSED',slot:1,value:true,source:'IDLE',observedAt:null,uptimeMs:2000},
      {id:report.bootId+'-2',bootId:report.bootId,sequence:2,kind:'SENSOR_CHANGED',slot:2,value:true,source:'IDLE',observedAt:Date.now(),uptimeMs:3000}];
    await exchange({reportSequence:5,hardwareEvents:events});await exchange({reportSequence:6,hardwareEvents:events});
    const duplicateState=await json(await request(a.token,path+'control/'));assert.equal(duplicateState.hardwareEvents.length,2);
    assert.deepEqual((await json(await request(a.token,path))).slots.map(s=>s.stock),stockBefore);
    report.hardwareEvents=[];
    const expiring=await json(await command(set(1,false,{expiresInMs:5000})));
    await new Promise(r=>setTimeout(r,5500));control=await json(await request(a.token,path+'control/'));
    assert.equal(control.commands.find(c=>c.id===expiring.command.id).status,'expired');
    offered=await exchange({reportSequence:7});assert(!offered.commands.some(c=>c.id===expiring.command.id));
    const rejected=await json(await command(set(1,false)));
    report.state.reminderActive[0]=true;
    await exchange({reportSequence:8,acks:[{id:rejected.command.id,sequence:rejected.command.sequence,status:'error',code:'REMINDER_ACTIVE'}]});
    await page.getByRole('button',{name:'Actualizar estado',exact:true}).click();await expect(page.locator('[data-control-panel]')).toContainText('Hay un recordatorio activo. Tiene prioridad.');
    checks.push('General physical events deduplicated without occurrenceId, stock unchanged, expiry and visible reminder rejection');
    const queued=await json(await command({requestId:id(),action:'TEST_MODE',parameters:{enabled:true,durationMs:60000}}));
    const previousSession=report.sessionId;
    report.state={...report.state,leds:[false,false,false,false],reminderActive:[false,false,false,false],ledOrigins:['IDLE','IDLE','IDLE','IDLE'],testModeUntil:null};
    offered=await exchange({reportSequence:1,sessionId:id().slice(0,16),bootId:'fedcba0987654321',acks:[]});
    assert(!offered.commands.length);assert(offered.sequenceFloor>=queued.command.sequence);
    const reset=await json(await request(a.token,path+'control/'));assert.equal(reset.commands.find(c=>c.id===queued.command.id).resultCode,'CONNECTION_RESET');
    assert.equal((await request(device.secret,path+'exchange/','POST',{...report,sessionId:previousSession,bootId:'1234567890abcdef',reportSequence:9})).status,409);
    assert.equal((await json(await request(device.secret,path+'plan/'))).schema,1);
    checks.push('Reboot/reconnection retires old session, cancels manual tests and preserves legacy plan');
    if(production){
      // Real elapsed server time, no forged timestamps or mutation of production clocks.
      for(let interval=0;interval<3;interval++)await new Promise(r=>setTimeout(r,31000));
      const stale=await json(await request(a.token,path+'control/'));assert.equal(stale.connection.status,'offline');
      await page.getByRole('button',{name:'Actualizar estado',exact:true}).click();await expect(page.locator('[data-control-panel]')).toContainText('Sin conexión reciente');
      checks.push('Actual 90-second stale threshold shown in the public browser');
    }
    assert.deepEqual(errors,[]);
    await writeFile(resolve(output,'result.json'),JSON.stringify({passed:true,base,production,physicalHardware:false,participant:'ESP32 represented by API test client; Android repository untouched',deviceId:device.id,checks},null,2));
    console.log(JSON.stringify({passed:true,evidence:resolve(output,'result.json'),physicalHardware:false,checks:checks.length}));
  }finally{await browser?.close();await stopOwned(server);await Promise.all(apps.map(app=>deleteApp(app)));if(logs)await writeFile(resolve(output,'django.log'),logs);}
});
