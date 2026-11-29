// Explicit production acceptance with two previously provisioned isolated users.
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {mkdir,writeFile} from 'node:fs/promises';
import {resolve} from 'node:path';
import {homedir} from 'node:os';
import {spawnSync,spawn} from 'node:child_process';
import {initializeApp,deleteApp} from 'firebase/app';
import {getAuth,signInWithEmailAndPassword} from 'firebase/auth';
import {chromium,expect} from '@playwright/test';
import {firebaseConfig} from '../frontend/firebase-config.js';
import {browserOptions} from '../../scripts/test-platform.mjs';

test('production private photos move from web to Android and back with account isolation',{timeout:240000},async()=>{
 const args=process.argv.slice(2),value=name=>args[args.indexOf(name)+1];
 assert(args.includes('--production')&&args.includes('--fixture')&&args.includes('--joint-evidence')&&args.includes('--serial')&&args.includes('--android-root'));
 const cfg=JSON.parse(readFileSync(resolve(value('--fixture')),'utf8'));
 assert.equal(cfg.base,'https://www.dispensalud.site');assert.equal(cfg.projectId,'dispensalud-130f5');
 assert(cfg.accounts.every(u=>u.created&&u.uid.startsWith('at-')&&u.email.endsWith('@example.test')));
 const fixture=JSON.parse(readFileSync(resolve(value('--joint-evidence'),'emulator-fixture.json'),'utf8'));
 assert.equal(fixture.uidA,cfg.accounts[0].uid);assert.equal(fixture.uidB,cfg.accounts[1].uid);
 const output=resolve(homedir(),'.codex/artifacts/dispensalud-production-photos',new Date().toISOString().replaceAll(/[:.]/g,'-'));
 await mkdir(output,{recursive:true});
 const serial=value('--serial');assert(/^emulator-\d+$/.test(serial));
 const adb=resolve(process.env.ANDROID_SDK_ROOT??resolve(process.env.LOCALAPPDATA,'Android/Sdk'),'platform-tools/adb.exe');
 const command=parameters=>{const r=spawnSync(adb,['-s',serial,...parameters],{encoding:'utf8',windowsHide:true,timeout:120000});assert.equal(r.status,0,r.stderr||r.stdout);return r.stdout;};
 const apps=[];let browser;
 try{
  const tokens=[];
  for(const u of cfg.accounts){const app=initializeApp(firebaseConfig,crypto.randomUUID());apps.push(app);const {user}=await signInWithEmailAndPassword(getAuth(app),u.email,u.password);assert.equal(user.uid,u.uid);assert(user.emailVerified);tokens.push(await user.getIdToken(true));}
  const request=(path,index=0)=>fetch(cfg.base+'/api/photos/v1/'+path,{headers:{Authorization:'Bearer '+tokens[index]}});
  const initial=await request('patients/'+fixture.patientId+'/');assert.equal(initial.status,200);
  const meta=await initial.json();assert(meta.photoId);fixture.photoId=meta.photoId;
  const path=resolve(output,'private-fixture.json');await writeFile(path,JSON.stringify(fixture));
  command(['install','-r',resolve(value('--android-root'),'app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk')]);
  command(['push',path,'/data/local/tmp/dispensalud-joint-fixture.json']);
  command(['shell','run-as','com.dante.dispensalud','cp','/data/local/tmp/dispensalud-joint-fixture.json','cache/joint-fixture.json']);
  const child=spawn(adb,['-s',serial,'shell','am','instrument','-w','-e','class','com.dante.dispensalud.JointProductFlowTest',
   '-e','jointProductionServices','true','-e','jointPhase','photos','com.dante.dispensalud.test/androidx.test.runner.AndroidJUnitRunner'],{windowsHide:true});
  let log='';child.stdout.on('data',s=>log+=s);child.stderr.on('data',s=>log+=s);
  const code=await new Promise((done,reject)=>{child.once('error',reject);child.once('exit',done)});
  await writeFile(resolve(output,'android.log'),log);assert.equal(code,0);assert.match(log,/OK \(1 test\)/,log);
  const native=JSON.parse(command(['shell','run-as','com.dante.dispensalud','cat','cache/joint-photos-result.json']));
  assert(native.webPhotoReadByAndroid&&native.nativeUiUploadConfirmed&&native.localFileRetained);assert.equal(native.firebaseEmulators,false);
  const changed=await(await request('patients/'+fixture.patientId+'/')).json();assert.equal(changed.photoId,native.photoId);assert.notEqual(changed.photoId,meta.photoId);
  assert.equal((await request('files/'+changed.photoId+'/',1)).status,404);
  browser=await chromium.launch(browserOptions());const page=await browser.newPage();
  await page.goto(cfg.base+'/ingresar/');await page.getByLabel('Correo electrónico',{exact:true}).fill(cfg.accounts[0].email);
  await page.getByLabel('Contraseña',{exact:true}).fill(cfg.accounts[0].password);await page.getByRole('button',{name:'Entrar a mi espacio →',exact:true}).click();
  await expect(page.locator('.page-heading h1')).toHaveText('Cuidar empieza aquí.');await page.goto(cfg.base+'/pacientes/');
  const image=page.locator(`[data-photo-subject="patient:${fixture.patientId}"] img`);await expect(image).toBeVisible();
  assert(await image.evaluate(el=>el.naturalWidth>0));
  const result={passed:true,at:new Date().toISOString(),project:cfg.projectId,base:cfg.base,scope:'Only newly provisioned isolated acceptance accounts',native,
   webPhotoReadByAndroid:true,androidPhotoVisibleInWeb:true,secondAccountDenied:true,previousPhotoId:meta.photoId,currentPhotoId:changed.photoId};
  await writeFile(resolve(output,'result.json'),JSON.stringify(result,null,2));console.log('Production photo acceptance passed: '+output);
 }finally{await browser?.close();for(const app of apps)await deleteApp(app);}
});
