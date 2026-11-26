package pe.dispensalud.portal;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.test.web.servlet.MockMvc;
import pe.dispensalud.core.*;
import pe.dispensalud.core.CareData.*;
import java.util.List;
import static org.mockito.Mockito.*;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.jwt;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@SpringBootTest(properties={"dispensalud.supervision.token=test-only-shared-token-01234567890123456789"})
@AutoConfigureMockMvc
class WorkspaceTest {
    @Autowired MockMvc mvc;
    @MockBean CareRepository repository;
    @MockBean SupervisionPort supervision;
    @MockBean JwtDecoder decoder;
    @BeforeEach void setup(){when(repository.snapshot(anyString())).thenReturn(new Snapshot(List.of(),List.of(),List.of()));}
    @Test void unauthenticatedWorkspaceIsRejected() throws Exception {
        mvc.perform(get("/workspace")).andExpect(status().isUnauthorized());verifyNoInteractions(repository);
    }
    @Test void cookiesAndFormTokensCannotAuthorizeMutations() throws Exception {
        mvc.perform(post("/patients").cookie(new jakarta.servlet.http.Cookie("JSESSIONID","fictitious-session"))
            .param("access_token","fictitious-token").param("nombre","FICTICIO"))
            .andExpect(status().isUnauthorized());
        verifyNoInteractions(repository);
    }
    @Test void createsPatientThroughMvcServiceAndPort() throws Exception {
        mvc.perform(post("/patients").with(jwt().jwt(j->j.subject("accountA")))
            .param("id","9be72146-2670-4676-96b2-171b76c79026").param("revision","0").param("mutationId","b93b5940-dfe3-4ce6-a3ab-044d93944277")
            .param("nombre","FICTICIO").param("edad","60").param("notas","").param("contactoEmergencia","Contacto"))
            .andExpect(status().isOk()).andExpect(content().string(org.hamcrest.Matchers.containsString("Paciente guardado")));
        verify(repository).writePatient(eq("accountA"),anyString(),eq(new Patient("FICTICIO",60,"","Contacto")),isNull(),eq(false),eq("b93b5940-dfe3-4ce6-a3ab-044d93944277"));
    }
    @Test void invalidFormDoesNotWriteAndPreservesDraft() throws Exception {
        mvc.perform(post("/patients").with(jwt()).param("nombre","FICTICIO").param("edad","131")
            .param("notas","").param("contactoEmergencia","Contacto").param("revision","0"))
            .andExpect(status().isUnprocessableEntity()).andExpect(content().string(org.hamcrest.Matchers.containsString("FICTICIO")));
        verify(repository,never()).writePatient(anyString(),anyString(),any(),any(),anyBoolean(),anyString());
    }
    @Test void thymeleafEscapesNames() throws Exception {
        when(repository.snapshot("accountA")).thenReturn(new Snapshot(List.of(new PatientRecord("p",
            new Patient("<script>alert(1)</script>",60,"","Contacto"),new Version(1,"v"),"time",false)),List.of(),List.of()));
        mvc.perform(get("/workspace").with(jwt().jwt(j->j.subject("accountA")))).andExpect(status().isOk())
            .andExpect(content().string(org.hamcrest.Matchers.containsString("&lt;script&gt;")))
            .andExpect(content().string(org.hamcrest.Matchers.not(org.hamcrest.Matchers.containsString("<script>alert(1)</script>"))));
    }
    @Test void domainFailuresKeepTheirHttpMeaningInCreateAndDeleteForms() throws Exception {
        String id="9be72146-2670-4676-96b2-171b76c79026";
        var expected=java.util.Map.of(CareFailure.Kind.CONFLICT,409,CareFailure.Kind.NOT_FOUND,404,
            CareFailure.Kind.FORBIDDEN,403,CareFailure.Kind.UNAVAILABLE,503,CareFailure.Kind.LIMIT,422);
        for (var entry:expected.entrySet()) {
            doThrow(new CareFailure(entry.getKey(),"Fallo operativo ficticio")).when(repository).findPatient("accountA",id);
            mvc.perform(post("/patients").with(jwt().jwt(j->j.subject("accountA")))
                .param("id",id).param("revision","0").param("mutationId","b93b5940-dfe3-4ce6-a3ab-044d93944277")
                .param("nombre","Borrador conservado").param("edad","60").param("notas","").param("contactoEmergencia","Contacto"))
                .andExpect(status().is(entry.getValue()))
                .andExpect(content().string(org.hamcrest.Matchers.containsString("Borrador conservado")));
            mvc.perform(post("/patients/delete").with(jwt().jwt(j->j.subject("accountA")))
                .param("id",id).param("revision","1").param("mutationId","b93b5940-dfe3-4ce6-a3ab-044d93944277"))
                .andExpect(status().is(entry.getValue()));
        }
        verify(repository,never()).writePatient(anyString(),anyString(),any(),any(),anyBoolean(),anyString());
    }
}
