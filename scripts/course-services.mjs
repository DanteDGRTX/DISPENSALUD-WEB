// Development/test process ownership. Never attaches to or terminates an existing service.
import {spawn} from 'node:child_process';
import {createWriteStream,existsSync} from 'node:fs';
import {mkdir} from 'node:fs/promises';
import {dirname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {randomBytes} from 'node:crypto';
import {createServer} from 'node:net';

export const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
export const web=resolve(root,'web');
export const java=process.env.DISPENSALUD_JAVA ?? (process.env.JAVA_HOME ? resolve(process.env.JAVA_HOME,'bin',process.platform==='win32'?'java.exe':'java') : 'java');
export async function freePorts(ports){
  for(const port of ports)await new Promise((ok,fail)=>{
    const server=createServer();server.once('error',()=>fail(Error(`Puerto ${port} ocupado; se conserva el proceso existente.`)));
    server.listen(port,'127.0.0.1',()=>server.close(ok));
  });
}
export async function stopOwned(child){
  if(!child?.pid||child.exitCode!==null)return;
  if(process.platform==='win32')await new Promise(done=>spawn(resolve(process.env.SystemRoot??'C:/Windows','System32/taskkill.exe'),['/PID',String(child.pid),'/T','/F'],{windowsHide:true,stdio:'ignore'}).on('exit',done));
  else {child.kill('SIGTERM');await new Promise(done=>child.once('exit',done));}
}
export async function startServices({port=8005,management=8091,supervision=8092,emulator=true,output=resolve(web,'build/course-browser')}={}){
  if(emulator&&process.env.FIRESTORE_EMULATOR_HOST!=='127.0.0.1:8089')throw Error('Inicia Auth/Firestore Emulator con el proyecto demo antes de usar este modo.');
  await freePorts([port,management,supervision]);await mkdir(output,{recursive:true});
  const env={...process.env,DISPENSALUD_SUPERVISION_TOKEN:randomBytes(48).toString('base64url'),
    DISPENSALUD_SUPERVISION_URL:`http://127.0.0.1:${supervision}`,DISPENSALUD_SUPERVISION_PORT:String(supervision),
    DISPENSALUD_SPRING_PORT:String(management),DISPENSALUD_SPRING_URL:`http://127.0.0.1:${management}`,
    DISPENSALUD_FIREBASE_EMULATORS:emulator?'1':'0',FIREBASE_PROJECT_ID:emulator?'demo-dispensalud-web':'dispensalud-130f5',
    DJANGO_DEBUG:'1',DJANGO_DATA_DIR:resolve(output,'data')};
  if(emulator){env.SPRING_PROFILES_ACTIVE='course-emulator';env.FIREBASE_WEB_API_KEY='demo-key';}
  else if(env.SPRING_PROFILES_ACTIVE==='course-emulator')delete env.SPRING_PROFILES_ACTIVE;
  const children=[],streams=[];
  const launch=(name,command,args,cwd=root)=>{
    const log=createWriteStream(resolve(output,name+'.log'),{flags:'a'});streams.push(log);
    const child=spawn(command,args,{cwd,env,windowsHide:true,stdio:['ignore','pipe','pipe']});
    child.once('error',()=>{child.startFailed=true;});
    child.stdout.pipe(log,{end:false});child.stderr.pipe(log,{end:false});children.push(child);return child;
  };
  const ready=async(child,url)=>{
    for(let n=0;n<150;n++){
      if(child.startFailed||child.exitCode!==null)throw Error('El servicio terminó; revisa el registro local: '+output);
      try{if((await fetch(url,{signal:AbortSignal.timeout(800)})).ok)return;}catch{}
      await new Promise(done=>setTimeout(done,200));
    }throw Error('El servicio no estuvo listo: '+url);
  };
  const jar=(service)=>{
    const path=resolve(root,`spring/${service}/target/${service}-1.0.0-SNAPSHOT.jar`);
    if(!existsSync(path))throw Error('Primero compila Spring: '+path);return path;
  };
  let supervisor;
  const startSupervision=async()=>{supervisor=launch('supervision',java,['-Xms32m','-Xmx160m','-jar',jar('supervision')]);await ready(supervisor,`http://127.0.0.1:${supervision}/health`);};
  const stop=async()=>{for(const child of [...children].reverse())await stopOwned(child);for(const stream of streams)stream.end();};
  try{
    await startSupervision();
    const portal=launch('management',java,['-Xms32m','-Xmx192m','-jar',jar('portal')]);await ready(portal,`http://127.0.0.1:${management}/health`);
    const python=resolve(web,process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python');
    const migration=launch('migrate',python,['manage.py','migrate','--noinput'],web);
    const migrated=await new Promise((done,reject)=>{migration.once('exit',done);migration.once('error',reject);});
    if(migrated!==0)throw Error('No se pudieron preparar las sesiones técnicas locales.');
    const django=launch('django',python,['manage.py','runserver',`127.0.0.1:${port}`,'--noreload'],web);
    await ready(django,`http://127.0.0.1:${port}/salud/`);
    return {base:`http://localhost:${port}`,management:`http://127.0.0.1:${management}`,stop,startSupervision,
      stopSupervision:()=>stopOwned(supervisor),output,
      async seedInventory(uid){
        if(!emulator)throw Error('No se generan cuentas administrativas fuera del emulador local.');
        const seed=launch('inventory-demo',python,['manage.py','seed_inventory_demo','--uid',uid,'--output',resolve(output,'administracion-ficticia.json')],web);
        const code=await new Promise((done,reject)=>{seed.once('exit',done);seed.once('error',reject);});
        if(code!==0)throw Error('No se pudo preparar el inventario ficticio local.');
      }};
  }catch(error){await stop();throw error;}
}
