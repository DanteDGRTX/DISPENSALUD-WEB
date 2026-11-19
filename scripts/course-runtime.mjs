import {startServices,web,root} from './course-services.mjs';
import {resolve} from 'node:path';
import {seedCourseDemo} from './course-fixtures.mjs';
import {writeFile,readFile} from 'node:fs/promises';

const args=process.argv.slice(2),port=Number(args.includes('--port')?args[args.indexOf('--port')+1]:8000);
if(!Number.isInteger(port)||port<1024||port>65535)throw Error('Puerto inválido.');
const emulator=args.includes('--emulators');
const services=await startServices({port,emulator,output:resolve(web,'build/course-local')});
try { if(emulator){const account=await seedCourseDemo(services.output);await services.seedInventory(account.uid);} }
catch(error){await services.stop();throw error;}
const startedAt=new Date(Date.now()-process.uptime()*1000).toISOString();
await writeFile(resolve(services.output,'runtime.json'),JSON.stringify({pid:process.pid,startedAt,port,emulator,script:resolve(root,'scripts/course-runtime.mjs')},null,2));
console.log(`Dispensalud local: ${services.base} · Pacientes usa Spring MVC; supervisión en servicio separado.`);
console.log(`Inventario React/Django: ${services.base}/inventario/ · Administración: ${services.base}/administracion/`);
console.log(emulator?'EMULADORES: solo cuentas y datos ficticios.':'FIREBASE REAL: las operaciones de tu cuenta se guardan en el proyecto existente.');
console.log('Ctrl+C detiene únicamente los procesos iniciados por este comando.');
let stopping=false;
const finish=async()=>{if(stopping)return;stopping=true;await services.stop();process.exit(0);};
process.on('SIGINT',finish);process.on('SIGTERM',finish);
// Local control file, not an HTTP admin endpoint. PID/time prevents stale requests.
setInterval(async()=>{
  try{const request=JSON.parse(await readFile(resolve(services.output,'stop-request.json'),'utf8'));
    if(request.pid===process.pid&&request.startedAt===startedAt)await finish();
  }catch{/* No stop requested, or an unrelated/stale file. */}
},300);
await new Promise(()=>{});
