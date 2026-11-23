package pe.dispensalud.portal.security;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.*;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.jwt.*;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.web.client.RestClient;
import pe.dispensalud.portal.config.FirebaseEnvironment;
import com.nimbusds.jwt.JWTParser;
import com.nimbusds.jwt.PlainJWT;
import java.time.Instant;
import java.util.HashMap;

@Configuration
public class SecurityConfig {
    @Bean public JwtDecoder jwtDecoder(@Value("${dispensalud.firebase.project}") String project,
            @Value("${dispensalud.firebase.api-key}") String key, RestClient client, FirebaseEnvironment environment) {
        var validator = new DelegatingOAuth2TokenValidator<>(
            JwtValidators.createDefaultWithIssuer("https://securetoken.google.com/" + project),
            new FirebaseClaimsValidator(project, key, client, environment.identityBase()));
        if (environment.emulator()) return token -> {
            try {
                var parsed=JWTParser.parse(token);
                if (!(parsed instanceof PlainJWT)) throw new IllegalArgumentException();
                var values=new HashMap<String,Object>(parsed.getJWTClaimsSet().getClaims());
                for (String claim : new String[]{"iat","exp","nbf"}) {
                    Object value=values.get(claim);
                    if (value instanceof java.util.Date date) values.put(claim,date.toInstant());
                }
                Jwt jwt=new Jwt(token,(Instant)values.get("iat"),(Instant)values.get("exp"),parsed.getHeader().toJSONObject(),values);
                if (validator.validate(jwt).hasErrors()) throw new IllegalArgumentException();
                return jwt;
            } catch (Exception invalid) { throw new BadJwtException("Sesión local no válida."); }
        };
        NimbusJwtDecoder decoder = NimbusJwtDecoder.withJwkSetUri(
            "https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com").build();
        decoder.setJwtValidator(validator);
        return decoder;
    }
    @Bean SecurityFilterChain security(HttpSecurity http) throws Exception {
        // Header-only Bearer API: never authenticate mutations from cookies or browser Basic auth.
        return http.csrf(csrf -> csrf.disable())
            .httpBasic(AbstractHttpConfigurer::disable)
            .formLogin(AbstractHttpConfigurer::disable)
            .logout(AbstractHttpConfigurer::disable)
            .sessionManagement(session -> session.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .authorizeHttpRequests(auth -> auth.requestMatchers("/health").permitAll().anyRequest().authenticated())
            .oauth2ResourceServer(resource -> resource.jwt(jwt -> {}))
            .headers(headers -> headers.cacheControl(cache -> {}))
            .build();
    }
}
