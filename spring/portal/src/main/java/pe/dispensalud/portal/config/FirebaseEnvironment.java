package pe.dispensalud.portal.config;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.env.Environment;
import org.springframework.core.env.Profiles;
import org.springframework.stereotype.Component;

/** Fixed endpoints. Demo authentication can never reach production Firestore. */
@Component
public final class FirebaseEnvironment {
    private final String project;
    private final boolean emulator;
    public FirebaseEnvironment(@Value("${dispensalud.firebase.project}") String project,
            @Value("${dispensalud.firebase.emulators:false}") boolean emulator,
            @Value("${server.address}") String address, Environment environment) {
        if (!project.matches("[a-z0-9-]{3,80}")) throw new IllegalArgumentException("Proyecto inválido.");
        if (emulator && (!project.equals("demo-dispensalud-web") || !address.equals("127.0.0.1") ||
                !environment.acceptsProfiles(Profiles.of("course-emulator"))))
            throw new IllegalArgumentException("Emuladores requieren perfil course-emulator, proyecto demo y loopback.");
        this.project=project; this.emulator=emulator;
    }
    public String project() { return project; }
    public boolean emulator() { return emulator; }
    public String firestoreBase() { return emulator ? "http://127.0.0.1:8089" : "https://firestore.googleapis.com"; }
    public String identityBase() { return emulator ? "http://127.0.0.1:9098/identitytoolkit.googleapis.com" : "https://identitytoolkit.googleapis.com"; }
}
