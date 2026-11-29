package pe.dispensalud.portal;

import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;
import pe.dispensalud.portal.config.FirebaseEnvironment;
import static org.junit.jupiter.api.Assertions.*;

class FirebaseEnvironmentTest {
    @Test void productionDecoderRejectsUnsignedTokensEvenWithTheDemoProfilePresent() {
        var environment=new MockEnvironment();environment.setActiveProfiles("course-emulator");
        var production=new FirebaseEnvironment("dispensalud-130f5",false,"127.0.0.1",environment);
        var decoder=new pe.dispensalud.portal.security.SecurityConfig().jwtDecoder("dispensalud-130f5","public-test-key",org.springframework.web.client.RestClient.create(),production);
        assertInstanceOf(org.springframework.security.oauth2.jwt.NimbusJwtDecoder.class,decoder);
        String unsigned=new com.nimbusds.jwt.PlainJWT(new com.nimbusds.jwt.JWTClaimsSet.Builder().subject("fictitious").build()).serialize();
        assertThrows(org.springframework.security.oauth2.jwt.JwtException.class,()->decoder.decode(unsigned));
    }
    @Test void emulatorNeedsDemoProjectProfileAndLoopbackTogether() {
        var environment=new MockEnvironment();
        assertThrows(IllegalArgumentException.class,()->new FirebaseEnvironment("demo-dispensalud-web",true,"127.0.0.1",environment));
        environment.setActiveProfiles("course-emulator");
        assertThrows(IllegalArgumentException.class,()->new FirebaseEnvironment("dispensalud-130f5",true,"127.0.0.1",environment));
        assertThrows(IllegalArgumentException.class,()->new FirebaseEnvironment("demo-dispensalud-web",true,"0.0.0.0",environment));
        var local=new FirebaseEnvironment("demo-dispensalud-web",true,"127.0.0.1",environment);
        assertEquals("http://127.0.0.1:8089",local.firestoreBase());
        assertTrue(local.identityBase().startsWith("http://127.0.0.1:9098/"));
        var production=new FirebaseEnvironment("dispensalud-130f5",false,"127.0.0.1",environment);
        assertEquals("https://firestore.googleapis.com",production.firestoreBase());
    }
}
