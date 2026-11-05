package org.mathhub.admin;

import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.UserResponse;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;

@Service
public class AdminUserService {
    private final JdbcTemplate jdbcTemplate;
    private final PasswordEncoder passwordEncoder;
    private final JdbcUserDetailsService userDetailsService;

    public AdminUserService(
            JdbcTemplate jdbcTemplate,
            PasswordEncoder passwordEncoder,
            JdbcUserDetailsService userDetailsService) {
        this.jdbcTemplate = jdbcTemplate;
        this.passwordEncoder = passwordEncoder;
        this.userDetailsService = userDetailsService;
    }

    @Transactional
    public UserResponse create(AdminUserController.CreateUserRequest request) {
        String username = request.username().strip().toLowerCase(Locale.ROOT);
        String email = request.email() == null || request.email().isBlank()
                ? null
                : request.email().strip().toLowerCase(Locale.ROOT);
        Set<String> roleCodes = new LinkedHashSet<>();
        for (String roleCode : request.roles()) {
            String normalizedRole = roleCode.toLowerCase(Locale.ROOT);
            if (!Set.of("student", "teacher", "admin").contains(normalizedRole)) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "角色代码无效。 ");
            }
            roleCodes.add(normalizedRole);
        }

        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbcTemplate.update(connection -> {
            PreparedStatement statement = connection.prepareStatement(
                    "INSERT INTO users(username,email,password_hash,display_name,status) VALUES (?,?,?,?, 'active')",
                    Statement.RETURN_GENERATED_KEYS);
            statement.setString(1, username);
            statement.setString(2, email);
            statement.setString(3, passwordEncoder.encode(request.password()));
            statement.setString(4, request.displayName().strip());
            return statement;
        }, keyHolder);
        long userId = keyHolder.getKey().longValue();

        for (String roleCode : roleCodes) {
            Long roleId = jdbcTemplate.query(
                    "SELECT id FROM roles WHERE code = ?",
                    result -> result.next() ? result.getLong("id") : null,
                    roleCode);
            if (roleId == null) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "指定的角色尚未配置。 ");
            }
            jdbcTemplate.update("INSERT INTO user_roles(user_id,role_id) VALUES (?,?)", userId, roleId);
        }

        UserDetails user = userDetailsService.loadUserByUsername(username);
        return UserResponse.from((MathHubUserPrincipal) user);
    }
}
