import {initializeApp,deleteApp} from 'firebase/app';
import {getAuth,connectAuthEmulator,createUserWithEmailAndPassword,sendEmailVerification,applyActionCode,reload} from 'firebase/auth';
import {getFirestore,connectFirestoreEmulator} from 'firebase/firestore';
import {AccountRepository} from '../frontend/repository.js';
import {limaDay} from '../frontend/contract.js';
// Optional local demonstration account. Never runs against Firebase production.
import {writeFile} from 'node:fs/promises';
import {randomUUID,randomBytes} from 'node:crypto';
import {resolve} from 'node:path';

export async function seedCourseDemo(output){
  if(process.env.FIRESTORE_EMULATOR_HOST!=='127.0.0.1:8089')throw Error('Fixtures disponibles solo dentro del emulador local.');
  const projectId='demo-dispensalud-web',app=initializeApp({projectId,apiKey:'demo-key'},'course-demo-'+randomUUID());
  try{
    const auth=getAuth(app);connectAuthEmulator(auth,'http://127.0.0.1:9098',{disableWarnings:true});
    const email='curso-'+randomUUID()+'@example.test',password='Curso!'+randomBytes(18).toString('base64url');
    const {user}=await createUserWithEmailAndPassword(auth,email,password);await sendEmailVerification(user);
    const inbox=await(await fetch(`http://127.0.0.1:9098/emulator/v1/projects/${projectId}/oobCodes`)).json();
    await applyActionCode(auth,inbox.oobCodes.find(code=>code.email===email).oobCode);await reload(user);
    await user.getIdToken(true);
    const db=getFirestore(app);connectFirestoreEmulator(db,'127.0.0.1',8089);
    const repository=new AccountRepository(db,user.uid),patient=randomUUID(),treatment=randomUUID(),at=Date.now()-3600000;
    await repository.save('preferences','presentation',{profile:'Cuidador'});
    await repository.save('patients',patient,{nombre:'FICTICIO · Demostración del curso',edad:60,foto:null,notas:'Cuenta e información solo del emulador local.',contactoEmergencia:'Contacto ficticio'});
    await repository.save('treatments',treatment,{patientId:patient,medicamento:'FICTICIO · Ejemplo',dosis:'1 unidad de demostración',horarios:['09:00'],compartimento:1,fechaInicio:limaDay(at),fechaFin:null,activo:true,scheduleRevision:0});
    for(const state of ['PENDING','TAKEN'])await repository.save('doseEvents',randomUUID(),{patientId:patient,treatmentId:treatment,fechaHoraProgramada:at,fechaHoraReal:state==='TAKEN'?at:null,estado:state});
    const path=resolve(output,'acceso-ficticio.json');
    await writeFile(path,JSON.stringify({emuladorLocal:true,projectId,email,password,nota:'Datos ficticios, sin acceso a Firebase real. Solo válidos mientras corre este emulador. Archivo excluido de Git.'},null,2));
    console.log('Acceso ficticio para probar la interfaz: '+path);
  }finally{await deleteApp(app);}
}
