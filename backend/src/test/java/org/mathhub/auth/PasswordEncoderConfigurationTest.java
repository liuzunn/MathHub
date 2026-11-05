package org.mathhub.auth;

import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.DelegatingPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.crypto.password.Pbkdf2PasswordEncoder;

class PasswordEncoderConfigurationTest {
    @Test
    void newPasswordsUsePbkdf2AndCanBeVerified() {
        PasswordEncoder encoder = new DelegatingPasswordEncoder("pbkdf2", Map.of(
                "pbkdf2", Pbkdf2PasswordEncoder.defaultsForSpringSecurity_v5_8(),
                "bcrypt", new BCryptPasswordEncoder()));
        String password = "mathhub-unique-dev-password";

        String encoded = encoder.encode(password);

        assertTrue(encoded.startsWith("{pbkdf2}"));
        assertNotEquals(password, encoded);
        assertTrue(encoder.matches(password, encoded));
    }
}
