package pe.dispensalud.core;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.*;
import pe.dispensalud.core.CareData.*;
import java.util.*;

class PatientServiceTest {
    static class Memory implements CareRepository {
        PatientRecord row; boolean hasHistory; int writes;
        public Snapshot snapshot(String uid) {
            return new Snapshot(row==null?List.of():List.of(row), List.of(),
                hasHistory?List.of(new Dose("d","p","t",1,"PENDING")):List.of());
        }
        public PatientRecord findPatient(String uid,String id){return row;}
        public void writePatient(String uid,String id,Patient body,PatientRecord expected,boolean deleted,String mutationId){
            writes++; row=new PatientRecord(id,body,new Version(expected==null?1:expected.version().revision()+1,mutationId),"server-time",deleted);
        }
    }
    Patient sample(){return new Patient("FICTICIO",60,"","Contacto ficticio");}
    @Test void retryAfterLostCreateResponseDoesNotDuplicateThePatient() {
        Memory db=new Memory();var service=new PatientService(db);
        String id=UUID.randomUUID().toString(),mutation=UUID.randomUUID().toString();
        var draft=new Version(0,mutation);
        service.save("a",id,sample(),draft);service.save("a",id,sample(),draft);
        assertEquals(1,db.writes);assertEquals(id,db.row.id());assertEquals(mutation,db.row.version().mutationId());
        assertThrows(CareFailure.class,()->service.save("a",id,new Patient("Otro ficticio",60,"","Contacto"),draft));
        assertEquals(1,db.writes);
    }
    @Test void staleEditsCannotOverwriteConfirmedChanges(){
        Memory db=new Memory();db.row=new PatientRecord("p",sample(),new Version(2,"new"),"time",false);
        assertThrows(CareFailure.class,()->new PatientService(db).save("a","p",sample(),new Version(1,"old")));
        assertEquals(0,db.writes);
    }
    @Test void historyPreventsRemoval(){
        Memory db=new Memory();db.row=new PatientRecord("p",sample(),new Version(1,"v"),"time",false);db.hasHistory=true;
        assertThrows(CareFailure.class,()->new PatientService(db).remove("a","p",new Version(1,"v")));
        assertEquals(0,db.writes);
    }
    @Test void removalIsATombstoneAndBumpsVersion(){
        Memory db=new Memory();db.row=new PatientRecord("p",sample(),new Version(1,"v"),"time",false);
        new PatientService(db).remove("a","p",new Version(1,"v"));
        assertTrue(db.row.deleted());assertEquals(2,db.row.version().revision());assertEquals(sample(),db.row.body());
    }
    @Test void invalidPatientNeverReachesPersistence(){
        assertThrows(IllegalArgumentException.class,()->new Patient(" ",131,"",""));
    }
}
