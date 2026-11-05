package org.mathhub.admin;

import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.Locale;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;

@Component
public class BootstrapAdminInitializer implements ApplicationRunner {
    private final JdbcTemplate jdbcTemplate;
    private final PasswordEncoder passwordEncoder;
    private final boolean enabled;
    private final String username;
    private final String password;
    private final String displayName;

    public BootstrapAdminInitializer(
            JdbcTemplate jdbcTemplate,
            PasswordEncoder passwordEncoder,
            @Value("${mathhub.auth.bootstrap-admin.enabled:false}") boolean enabled,
            @Value("${mathhub.auth.bootstrap-admin.username:}") String username,
            @Value("${mathhub.auth.bootstrap-admin.password:}") String password,
            @Value("${mathhub.auth.bootstrap-admin.display-name:系统管理员}") String displayName) {
        this.jdbcTemplate = jdbcTemplate;
        this.passwordEncoder = passwordEncoder;
        this.enabled = enabled;
        this.username = username;
        this.password = password;
        this.displayName = displayName;
    }

    @Override
    @Transactional
    public void run(ApplicationArguments args) {
        if (enabled) {
            createIfMissing();
        }
    }

    private void createIfMissing() {
        if (!StringUtils.hasText(username) || !StringUtils.hasText(password) || password.length() < 12) {
            throw new IllegalStateException("Bootstrap admin requires a username and a password of at least 12 characters.");
        }

        String normalizedUsername = username.strip().toLowerCase(Locale.ROOT);
        Integer existing = jdbcTemplate.queryForObject(
                "SELECT COUNT(*) FROM users WHERE username = ?", Integer.class, normalizedUsername);
        if (existing != null && existing > 0) {
            return;
        }

        Long adminRoleId = jdbcTemplate.queryForObject(
                "SELECT id FROM roles WHERE code = 'admin'", Long.class);
        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbcTemplate.update(connection -> {
            PreparedStatement statement = connection.prepareStatement(
                    "INSERT INTO users(username,password_hash,display_name,status) VALUES (?,?,?, 'active')",
                    Statement.RETURN_GENERATED_KEYS);
            statement.setString(1, normalizedUsername);
            statement.setString(2, passwordEncoder.encode(password));
            statement.setString(3, displayName.strip());
            return statement;
        }, keyHolder);
        jdbcTemplate.update(
                "INSERT INTO user_roles(user_id,role_id) VALUES (?,?)", keyHolder.getKey().longValue(), adminRoleId);
    }
}
