package org.mathhub.auth;

import java.util.List;
import java.util.Locale;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.core.userdetails.UserDetailsService;
import org.springframework.security.core.userdetails.UsernameNotFoundException;
import org.springframework.stereotype.Service;

@Service
public class JdbcUserDetailsService implements UserDetailsService {
    private static final String USER_BY_USERNAME = """
            SELECT u.id, u.username, u.password_hash, u.display_name, u.status, r.code AS role_code
            FROM users u
            LEFT JOIN user_roles ur ON ur.user_id = u.id
            LEFT JOIN roles r ON r.id = ur.role_id
            WHERE u.username = ?
            ORDER BY r.code
            """;

    private final JdbcTemplate jdbcTemplate;

    public JdbcUserDetailsService(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    @Override
    public UserDetails loadUserByUsername(String username) throws UsernameNotFoundException {
        List<UserRow> rows = jdbcTemplate.query(USER_BY_USERNAME, (result, rowNumber) -> new UserRow(
                result.getLong("id"),
                result.getString("username"),
                result.getString("password_hash"),
                result.getString("display_name"),
                "active".equals(result.getString("status")),
                result.getString("role_code")), username);

        if (rows.isEmpty()) {
            throw new UsernameNotFoundException("User was not found");
        }

        UserRow user = rows.getFirst();
        List<String> roles = rows.stream()
                .map(UserRow::roleCode)
                .filter(role -> role != null && !role.isBlank())
                .distinct()
                .toList();
        List<GrantedAuthority> authorities = roles.stream()
                .map(role -> new SimpleGrantedAuthority("ROLE_" + role.toUpperCase(Locale.ROOT)))
                .map(authority -> (GrantedAuthority) authority)
                .toList();

        return new MathHubUserPrincipal(
                user.id(), user.username(), user.passwordHash(), user.displayName(), user.enabled(), roles, authorities);
    }

    private record UserRow(
            long id,
            String username,
            String passwordHash,
            String displayName,
            boolean enabled,
            String roleCode) {}
}
