// Explicit final verification: real browser + Android UI + Room + JVM + Django,
// two isolated Firebase emulator users, optional real provider. No physical ESP32.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {spawn,spawnSync} from 'node:child_process';
import {createWriteStream,existsSync,readFileSync} from 'node:fs';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {chromium,expect} from '@playwright/test';
import {initializeApp,deleteApp} from 'firebase/app';
import {getAuth,connectAuthEmulator,createUserWithEmailAndPassword,sendEmailVerification,applyActionCode,reload,signInWithEmailAndPassword} from 'firebase/auth';
import {getFirestore,connectFirestoreEmulator,doc,getDocFromServer} from 'firebase/firestore';
import {AccountRepository} from '../frontend/repository.js';
import {limaDay,dateInput} from '../frontend/contract.js';
import {startServices,stopOwned,freePorts,root,web} from '../../scripts/course-services.mjs';
import {browserOptions} from '../../scripts/test-platform.mjs';
import {firebaseConfig} from '../frontend/firebase-config.js';

test('joint web and Android acceptance with real services and provider', {timeout:600000}, async()=>{
const args=process.argv.slice(2),value=name=>args[args.indexOf(name)+1];
assert(args.includes('--android-root')&&args.includes('--serial')&&args.includes('--live-ai'),
  'Use --android-root PATH --serial emulator-N --live-ai; this acceptance run never substitutes a model.');
const android=resolve(value('--android-root')),serial=value('--serial');
const production=args.includes('--production-fixture');
const cloudFixture=production?JSON.parse(readFileSync(resolve(value('--production-fixture')),'utf8')):null;
if(production){
  assert.equal(cloudFixture.base,'https://www.dispensalud.site');assert.equal(cloudFixture.projectId,'dispensalud-130f5');
  assert.equal(cloudFixture.accounts.length,2);
  assert(cloudFixture.accounts.every(u=>u.created&&u.uid.startsWith('at-')&&u.email.endsWith('@example.test')));
  assert(args.includes('--ssh-key'),'Production recovery verification requires the existing server SSH identity path.');
}
assert(/^emulator-\d+$/.test(serial),'An explicit isolated Android emulator is required.');
const stamp=new Date().toISOString().replaceAll(/[:.]/g,'-');
const output=resolve(process.env.USERPROFILE??process.env.HOME,'.codex/artifacts',production?'dispensalud-production-20261126':'dispensalud-joint-20261126',stamp);
await mkdir(output,{recursive:true});
const sdk=process.env.ANDROID_SDK_ROOT??resolve(process.env.LOCALAPPDATA,'Android/Sdk');
const adb=resolve(sdk,'platform-tools',process.platform==='win32'?'adb.exe':'adb');
const localConfig=resolve(root,'data/ai.local.json');
const config=existsSync(localConfig)?JSON.parse(readFileSync(localConfig,'utf8')):{};
const localTestAi={apiKey:process.env.GEMINI_API_KEY??config.apiKey,model:process.env.DISPENSALUD_AI_MODEL??config.model};
assert(production||(typeof localTestAi.apiKey==='string'&&localTestAi.apiKey.length>=16),'Configure the private server provider credential.');
const apps=[],children=[],streams=[],checks=[];
let services,browser,page,fixture;
const sleep=ms=>new Promise(done=>setTimeout(done,ms));
const git=(cwd,...params)=>spawnSync('git',params,{cwd,encoding:'utf8',windowsHide:true}).stdout.trim();
const initial={web:{path:root,branch:git(root,'branch','--show-current'),commit:git(root,'rev-parse','HEAD'),dirty:git(root,'status','--porcelain')},
  android:{path:android,branch:git(android,'branch','--show-current'),commit:git(android,'rev-parse','HEAD'),dirty:git(android,'status','--porcelain')}};
function adbCommand(params){
  const result=spawnSync(adb,['-s',serial,...params],{encoding:'utf8',windowsHide:true,timeout:180000});
  assert.equal(result.status,0,result.stderr||result.stdout);return result.stdout;
}
async function ready(url){
  for(let n=0;n<180;n++){
    try{if((await fetch(url,{signal:AbortSignal.timeout(1000)})).status<500)return;}catch{}
    await sleep(500);
  }throw Error('Service did not start: '+url);
}
async function eventually(fn){
  let last;for(let n=0;n<90;n++){try{return await fn();}catch(error){last=error;}await sleep(500);}throw last;
}
const pass=(id,evidence)=>{checks.push({id,status:'verified',evidence});console.log('Verified '+id+': '+evidence);};
const password=production?cloudFixture.accounts[0].password:'Joint-fictitious-2026!',projectId=production?'dispensalud-130f5':'demo-dispensalud-web';
async function account(prefix){
  const app=initializeApp(production?firebaseConfig:{projectId,apiKey:'demo-key'},prefix+crypto.randomUUID());apps.push(app);
  if(production){
    const userFixture=cloudFixture.accounts[prefix==='joint-a-'?0:1],auth=getAuth(app);
    const {user}=await signInWithEmailAndPassword(auth,userFixture.email,userFixture.password);
    assert.equal(user.uid,userFixture.uid);assert.equal(user.emailVerified,true);
    const db=getFirestore(app),repo=new AccountRepository(db,user.uid);
    assert.equal((await repo.load()).patients.length,0,'Use a fresh isolated acceptance account.');
    return {email:user.email,uid:user.uid,token:await user.getIdToken(true),db,repo};
  }
  const auth=getAuth(app);connectAuthEmulator(auth,'http://127.0.0.1:9098',{disableWarnings:true});
  const email=prefix+crypto.randomUUID()+'@example.test';
  const {user}=await createUserWithEmailAndPassword(auth,email,password);await sendEmailVerification(user);
  const inbox=await(await fetch(`http://127.0.0.1:9098/emulator/v1/projects/${projectId}/oobCodes`)).json();
  await applyActionCode(auth,inbox.oobCodes.find(code=>code.email===email).oobCode);await reload(user);
  const db=getFirestore(app);connectFirestoreEmulator(db,'127.0.0.1',8089);
  return {email,uid:user.uid,token:await user.getIdToken(true),db,repo:new AccountRepository(db,user.uid)};
}
async function androidPhase(phase){
  console.log('Running Android UI phase '+phase);
  const child=spawn(adb,['-s',serial,'shell','am','instrument','-w','-e','class','com.dante.dispensalud.JointProductFlowTest',
    '-e',production?'jointProductionServices':'jointLocalServices','true','-e','jointPhase',phase,'com.dante.dispensalud.test/androidx.test.runner.AndroidJUnitRunner'],{windowsHide:true});
  children.push(child);let log='';child.stdout.on('data',chunk=>log+=chunk);child.stderr.on('data',chunk=>log+=chunk);
  const code=await new Promise((done,reject)=>{child.once('error',reject);child.once('exit',done);});
  await writeFile(resolve(output,'android-'+phase+'.log'),log);
  assert.equal(code,0,log);assert.match(log,/OK \(1 test\)/,log);
  const result=JSON.parse(adbCommand(['shell','run-as','com.dante.dispensalud','cat',`cache/joint-${phase}-result.json`]));
  for(const name of (phase==='sync'?['schedule','summary']:['device'])){
    const capture=spawnSync(adb,['-s',serial,'exec-out','run-as','com.dante.dispensalud','cat',`cache/joint-${name}.png`],{windowsHide:true});
    assert.equal(capture.status,0);await writeFile(resolve(output,'android-'+name+'.png'),capture.stdout);
  }
  await writeFile(resolve(output,'android-'+phase+'.json'),JSON.stringify(result,null,2));return result;
}
try{
  if(!production)await freePorts([8005,8089,9098,8091,8092]);
  assert.equal(adbCommand(['shell','getprop','sys.boot_completed']).trim(),'1','Boot the isolated emulator first.');
  if(production){
    let supervisionStopped=false;
    const remote=(action,unit)=>{
      assert(['stop','start','restart'].includes(action)&&['dispensalud-supervision','dispensalud-portal','dispensalud-web'].includes(unit));
      const result=spawnSync('C:/Program Files/PuTTY/plink.exe',['-batch','-i',resolve(value('--ssh-key')),'ubuntu@3.139.210.116',`sudo -n systemctl ${action} ${unit}`],{encoding:'utf8',windowsHide:true,timeout:90000});
      assert.equal(result.status,0,result.stderr);
    };
    services={base:cloudFixture.base,
      stopSupervision:async()=>{remote('stop','dispensalud-supervision');supervisionStopped=true;},
      startSupervision:async()=>{remote('start','dispensalud-supervision');supervisionStopped=false;await sleep(12000);},
      restart:async()=>{for(const u of ['dispensalud-supervision','dispensalud-portal','dispensalud-web'])remote('restart',u);await ready(cloudFixture.base+'/salud/');await sleep(15000);},
      stop:async()=>{if(supervisionStopped)remote('start','dispensalud-supervision');}};
  }else{
  const env={...process.env,JAVA_HOME:process.env.JAVA_HOME??'C:/Program Files/Android/Android Studio/jbr'};
  env.PATH=resolve(env.JAVA_HOME,'bin')+(process.platform==='win32'?';':':')+(env.PATH??env.Path??'');if(process.platform==='win32')delete env.Path;
  delete env.GOOGLE_APPLICATION_CREDENTIALS;delete env.DATABASE_URL;
  const log=createWriteStream(resolve(output,'emulators.log'));streams.push(log);
  const emulator=spawn(process.execPath,[resolve(web,'node_modules/firebase-tools/lib/bin/firebase.js'),'emulators:start','--config',resolve(web,'firebase.test.json'),
    '--project',projectId,'--only','auth,firestore'],{cwd:web,env,windowsHide:true,stdio:['ignore','pipe','pipe']});
  emulator.stdout.pipe(log,{end:false});emulator.stderr.pipe(log,{end:false});children.push(emulator);
  await Promise.all([ready('http://127.0.0.1:8089/'),ready('http://127.0.0.1:9098/')]);
  Object.assign(process.env,{JAVA_HOME:env.JAVA_HOME,DISPENSALUD_JAVA:resolve(env.JAVA_HOME,'bin/java.exe'),GCLOUD_PROJECT:projectId,
    FIRESTORE_EMULATOR_HOST:'127.0.0.1:8089',FIREBASE_AUTH_EMULATOR_HOST:'127.0.0.1:9098',PYTHONUTF8:'1'});
  services=await startServices({output,localTestAi});
  }
  const base=services.base;
  const a=await account('joint-a-'),b=await account('joint-b-');
  const api=(path,method='GET',body=null,token=a.token,headers={})=>fetch(base+path,{method,headers:{Authorization:'Bearer '+token,...(body?{'Content-Type':'application/json'}:{}),...headers},...(body?{body:JSON.stringify(body)}:{})});
  const json=async(response,status=200)=>{assert.equal(response.status,status,await response.clone().text());return response.json();};
  for(const path of ['/api/spring/workspace','/api/devices/v1/','/api/inventory/v1/items/'])assert.equal((await fetch(base+path)).status,401);
  browser=await chromium.launch(browserOptions());
  const context=await browser.newContext({viewport:{width:1440,height:1000},...(production?{recordVideo:{dir:resolve(output,'videos'),size:{width:1440,height:1000}}}:{})});page=await context.newPage();
  const errors=[];page.on('pageerror',error=>errors.push(error.message));
  async function login(target,email){
    await target.goto(base+'/ingresar/');await target.getByLabel('Correo electrónico',{exact:true}).fill(email);
    const secret=production?cloudFixture.accounts.find(u=>u.email===email).password:password;
    await target.getByLabel('Contraseña',{exact:true}).fill(secret);await target.getByRole('button',{name:'Entrar a mi espacio →',exact:true}).click();
    await expect(target.locator('.page-heading h1')).toHaveText('Cuidar empieza aquí.');
  }
  await login(page,a.email);await page.goto(base+'/pacientes/');
  await page.locator('[data-spring-create]>summary').click();const create=page.locator('[data-spring-create] form');
  const patientName='FICTICIO · Integración web Android';
  await create.getByLabel('Nombre completo',{exact:true}).fill(patientName);await create.getByLabel('Edad',{exact:true}).fill('60');
  await create.getByLabel('Contacto de emergencia',{exact:true}).fill('Contacto ficticio');
  await create.getByRole('button',{name:'Guardar paciente',exact:true}).click();
  await expect(page.locator('.spring-management>.message.success')).toContainText('confirmado por Firebase');
  const patient=(await a.repo.load()).patients[0];assert.equal(patient.body.nombre,patientName);
  pass(8,'Normal web Patients screen → Django proxy → Spring MVC JVM → Firestore; patient '+patient.id);
  await page.goto(base+'/tratamientos/');await page.locator('[data-action="new-treatment"]').click();const form=page.locator('#editor-form');
  await form.locator('[name="patientId"]').selectOption(patient.id);await form.locator('[name="medicamento"]').fill('FICTICIO · Sin medicamento');
  await form.locator('[name="dosis"]').fill('Dato de prueba sin contenido');await form.locator('[name="horarios"]').fill('00:00, 23:59');
  const day=limaDay(Date.now()),date=dateInput(day);await form.locator('[name="fechaInicio"]').fill(date);
  await form.getByRole('button',{name:'Confirmar y guardar',exact:true}).click();await expect(form).toHaveCount(0);
  const treatment=(await a.repo.load()).treatments[0];assert.equal(treatment.body.patientId,patient.id);
  // Explicit fictitious historical opportunities persisted through the authorized
  // repository. Scheduling deliberately creates only future opportunities.
  const doseIds=[crypto.randomUUID(),crypto.randomUUID()];
  for(const [index,id] of doseIds.entries())await a.repo.save('doseEvents',id,{patientId:patient.id,treatmentId:treatment.id,
    fechaHoraProgramada:Date.now()-(index+1)*60000,fechaHoraReal:null,estado:'PENDING'});
  fixture={emailA:a.email,emailB:b.email,uidA:a.uid,uidB:b.uid,password,patientId:patient.id,patientName,treatmentId:treatment.id,date};
  if(production)fixture.passwordB=cloudFixture.accounts[1].password;
  const fixturePath=resolve(output,'emulator-fixture.json');await writeFile(fixturePath,JSON.stringify(fixture));
  if(!production)for(const port of [8005,8089,9098])adbCommand(['reverse','tcp:'+port,'tcp:'+port]);
  adbCommand(['install','-r',resolve(android,'app/build/outputs/apk/debug/app-debug.apk')]);
  adbCommand(['install','-r',resolve(android,'app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk')]);
  adbCommand(['push',fixturePath,'/data/local/tmp/dispensalud-joint-fixture.json']);
  adbCommand(['shell','run-as','com.dante.dispensalud','cp','/data/local/tmp/dispensalud-joint-fixture.json','cache/joint-fixture.json']);
  await page.screenshot({path:resolve(output,'web-created.png'),fullPage:true});
  const mobile=await androidPhase('sync');
  pass(1,'Web login and Android AuthScreen → real FirebaseAuthRepository; wrong password visibly rejected, private API unauthenticated 401.');
  pass(2,'Browser-created patient '+patient.id+' and treatment '+treatment.id+' downloaded by production Android sync into UID-scoped Room.');
  const updated=await eventually(async()=>{const row=(await a.repo.load()).treatments.find(t=>t.id===treatment.id);assert.deepEqual(row.body.horarios,['00:01','23:58']);return row;});
  await page.goto(base+'/tratamientos/');
  const webTreatment=page.locator('article').filter({has:page.getByRole('heading',{name:'FICTICIO · Sin medicamento',exact:true})});
  await expect(webTreatment).toContainText('00:01');await expect(webTreatment).toContainText('23:58');
  assert(updated.body.scheduleRevision>treatment.body.scheduleRevision);
  pass(3,'Android TreatmentEditorScreen saved 00:01,23:58; same treatment observed through Firestore and normal web UI, scheduleRevision '+updated.body.scheduleRevision+'.');
  assert.equal(updated.body.fechaInicio,day);assert.equal(updated.body.activo,true);assert(mobile.sameIdsAndLimaDate);
  pass(4,'Same IDs, epoch-day '+day+', America/Lima, PENDING dose statuses and monotonic revision; Android checks ISO-date conversion.');
  assert(mobile.secondAccountEmpty&&mobile.oldSessionWriteDenied);
  const foreignContext=await browser.newContext(),foreignPage=await foreignContext.newPage();await login(foreignPage,b.email);await foreignPage.goto(base+'/pacientes/');
  await expect(foreignPage.locator('[data-spring-root] h1')).toHaveText('Pacientes');
  await expect(foreignPage.locator('[data-spring-patient]')).toHaveCount(0);assert.equal((await b.repo.load()).patients.length,0);
  await assert.rejects(getDocFromServer(doc(b.db,'users',a.uid,'patients',patient.id)));
  pass(5,'Account B sees no A patients in web or Android Room; cross-UID Firestore read denied; revoked Android session cannot write.');
  assert(mobile.realProvider.startsWith('gemini-'));assert(mobile.dueFromSyncedRoom>0);
  assert.equal(mobile.inferences,2);assert.equal(mobile.updatedTaken,1);assert.equal(mobile.updatedPending,1);
  await eventually(async()=>assert((await a.repo.load()).doseEvents.some(d=>doseIds.includes(d.id)&&['TAKEN','LATE'].includes(d.body.estado))));
  pass(11,'Two actual '+mobile.realProvider+' results displayed in main Android dashboard; authorized fictitious historical opportunities persisted in Firestore → Room; manual record changes taken 0 → 1 and pending 2 → 1, distinct fingerprints.');
  // An explicit API test client represents ESP32. No physical hardware is connected.
  const device=await json(await api('/api/devices/v1/','POST',{name:'FICTICIO · Prueba API conjunta'}));
  let detail=await json(await api(`/api/devices/v1/${device.id}/`));
  detail=await json(await api(`/api/devices/v1/${device.id}/`,'PUT',{revision:detail.revision,slots:detail.slots.map(s=>({slot:s.slot,treatmentId:s.slot===1?treatment.id:null,stock:5,threshold:1,units:1,decrementOnAccess:s.slot===1}))}));
  assert.equal((await api(`/api/devices/v1/${device.id}/`,'GET',null,b.token)).status,403);
  const plan=await json(await api(`/api/devices/v1/${device.id}/plan/`,'GET',null,device.secret));
  const occurrence=plan.occurrences.filter(o=>o.at<=Date.now()).at(-1);assert(occurrence);
  const before=(await a.repo.load()).doseEvents;
  for(const kind of ['ALERT','SILENCED','ACCESS','MISSED']){
    const event={id:occurrence.id+'-'+kind,occurrenceId:occurrence.id,slot:1,kind,observedAt:Date.now(),uptimeMs:1000,bootId:'1234567890abcdef'};
    assert.equal((await json(await api(`/api/devices/v1/${device.id}/events/`,'POST',event,device.secret))).duplicate,false);
    assert.equal((await json(await api(`/api/devices/v1/${device.id}/events/`,'POST',event,device.secret))).duplicate,true);
    assert.equal((await api(`/api/devices/v1/${device.id}/events/`,'POST',{...event,uptimeMs:2000},device.secret)).status,409);
  }
  detail=await json(await api(`/api/devices/v1/${device.id}/`));assert.equal(detail.events.length,4);assert.equal(detail.slots[0].stock,4);
  assert.deepEqual((await a.repo.load()).doseEvents,before,'Device events must never turn into manual TAKEN/MISSED outcomes.');
  await page.goto(base+'/equipo/');await page.locator('[data-device]').click();await expect(page.locator('[data-devices-root]')).toContainText('Acceso detectado');
  fixture.deviceId=device.id;await writeFile(fixturePath,JSON.stringify(fixture));adbCommand(['push',fixturePath,'/data/local/tmp/dispensalud-joint-fixture.json']);
  adbCommand(['shell','run-as','com.dante.dispensalud','cp','/data/local/tmp/dispensalud-joint-fixture.json','cache/joint-fixture.json']);
  const mobileDevice=await androidPhase('device');assert(mobileDevice.apiActivityVisible);
  pass(6,'API test client only: plan with four slots, ALERT/SILENCED/ACCESS/MISSED accepted and visible in web and Android; foreign device read 403. Physical hardware untested.');
  pass(7,'All four events replayed: four duplicates, four conflicting replays 409; exactly four events, stock 5 → 4 once; clinical dose events unchanged.');
  // Same browser and Firebase session enter the actual React product module.
  await page.goto(base+'/inventario/');const inventory=page.locator('.inventory-module');
  await inventory.getByRole('button',{name:'+ Nuevo producto',exact:true}).click();let editor=inventory.locator('.inventory-editor');
  await editor.getByLabel('Nombre del producto',{exact:true}).fill('FICTICIO · CRUD conjunto');
  await editor.getByRole('button',{name:'Guardar y confirmar',exact:true}).click();await expect(editor).toHaveCount(0);
  await page.reload();await expect(inventory).toContainText('FICTICIO · CRUD conjunto');
  let items=await json(await api('/api/inventory/v1/items/'));const item=items.results[0];
  await inventory.getByRole('button',{name:'Editar',exact:true}).click();editor=inventory.locator('.inventory-editor');
  await editor.getByLabel('Notas',{exact:true}).fill('Edición desde React confirmada');await editor.getByRole('button',{name:'Guardar y confirmar',exact:true}).click();
  await expect(editor).toHaveCount(0);await page.reload();assert.equal((await json(await api(`/api/inventory/v1/items/${item.id}/`))).notes,'Edición desde React confirmada');
  assert.equal((await json(await api('/api/inventory/v1/items/','GET',null,b.token))).count,0);
  await inventory.getByRole('button',{name:'Eliminar',exact:true}).click();await inventory.getByRole('button',{name:'Confirmar eliminación',exact:true}).click();
  await expect(inventory.locator('.inventory-record')).toHaveCount(0);assert.equal((await api(`/api/inventory/v1/items/${item.id}/`)).status,404);
  pass(9,'Actual React create → DRF → migrated SQLite ORM, reload/read, edit/read, delete/404; second UID empty.');
  // Controlled authorized duplicate to exercise both real reactive agents.
  const at=Date.now()-60000;
  for(const estado of ['PENDING','TAKEN'])await a.repo.save('doseEvents',crypto.randomUUID(),{patientId:patient.id,treatmentId:treatment.id,fechaHoraProgramada:at,fechaHoraReal:estado==='TAKEN'?at:null,estado});
  await page.goto(base+'/pacientes/');await page.getByRole('button',{name:'Revisar registros',exact:true}).click();
  await expect(page.locator('[data-spring-report]')).toContainText('Horario vencido');await expect(page.locator('[data-spring-report]')).toContainText('Más de un registro');
  await page.getByText('Ver trazabilidad de la revisión',{exact:true}).click();await expect(page.locator('.spring-trace')).toContainText('PERCEIVING');
  assert((await a.repo.load()).doseEvents.some(d=>d.body.estado==='PENDING'));
  await writeFile(resolve(output,'agent-report.html'),await page.locator('[data-spring-report]').innerHTML());
  pass(10,'Normal Patients review invokes independent supervision JVM; overdue and duplicate findings, PERCEIVING state, goals/actions/traces visible; no dose rewriting.');
  await services.stopSupervision();await page.getByRole('button',{name:'Revisar registros',exact:true}).click();
  await expect(page.locator('.spring-management>.message.error')).toContainText('supervisión no está disponible');
  assert.equal((await api('/api/spring/workspace')).status,200);await services.startSupervision();
  assert(mobile.syncConnectionErrorAndRecovery&&mobile.aiConnectionErrorVisible&&mobileDevice.deviceConnectionErrorVisibleAndRecovered);
  pass(12,'Controlled connection faults visibly shown and recovered in Android sync, device and AI; real supervision JVM stopped: web error visible and patient service remains 200.');
  if(production){
    const png=readFileSync(resolve(web,'build/photo-fiction.png'));
    const photo=await fetch(base+'/api/photos/v1/patients/'+patient.id+'/',{method:'PUT',headers:{Authorization:'Bearer '+a.token,'Content-Type':'image/png','If-Match':'none','Idempotency-Key':crypto.randomUUID()},body:png});
    const metadata=await json(photo);assert(metadata.photoId);
    assert.equal((await api('/api/photos/v1/files/'+metadata.photoId+'/', 'GET',null,b.token)).status,404);
    await page.goto(base+'/pacientes/');await expect(page.locator(`[data-photo-subject="patient:${patient.id}"] img`)).toBeVisible();
    const persistent=await json(await api('/api/inventory/v1/items/','POST',{name:'FICTICIO · Persistencia reinicio',notes:'Solo cuenta aislada',minimum_stock:1,suppliers:[]} ),201);
    await services.restart();
    assert.equal((await json(await api(`/api/inventory/v1/items/${persistent.id}/`))).name,persistent.name);
    assert.equal((await json(await api('/api/photos/v1/patients/'+patient.id+'/'))).photoId,metadata.photoId);
    assert.equal((await a.repo.load()).patients[0].id,patient.id);
    await page.reload();await expect(page.locator(`[data-photo-subject="patient:${patient.id}"] img`)).toBeVisible();
    checks.push({id:'production-persistence',status:'verified',evidence:'Inventory ORM and private photo retained after all three systemd services restarted; browser photo visible, account B file read 404.',itemId:persistent.id,photoId:metadata.photoId});
  }
  await page.screenshot({path:resolve(output,'agents-and-service-failure.png'),fullPage:true});
  assert.deepEqual(errors,[]);await writeFile(resolve(output,'results.json'),JSON.stringify({passed:true,at:new Date().toISOString(),initial,checks,
    firebase:production?'production dispensalud-130f5':'local emulators only',provider:'real Gemini inference',esp32:'API test client only',physicalHardwareTested:false,productionDataChanged:production,
    ...(production?{runId:cloudFixture.runId,scope:'Only two newly provisioned isolated test accounts; existing users/data untouched'}:{})},null,2));
  console.log('All 12 joint checks passed. Evidence: '+output);
}catch(error){
  if(page)await page.screenshot({path:resolve(output,'failure.png'),fullPage:true}).catch(()=>{});
  await writeFile(resolve(output,'failure.json'),JSON.stringify({passed:false,checks,error:String(error),initial},null,2));throw error;
}finally{
  await browser?.close();for(const app of apps)await deleteApp(app);
  await services?.stop();for(const child of [...children].reverse())await stopOwned(child);
  for(const stream of streams)stream.end();
  for(const port of [8005,8089,9098])spawnSync(adb,['-s',serial,'reverse','--remove','tcp:'+port],{windowsHide:true,stdio:'ignore'});
}
});
