package org.mathhub.admin;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.mathhub.auth.UserResponse;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

/**
 * Lightweight directory lookup used by teacher/admin consoles (for example picking course members).
 * Loads users and their roles with a single query to avoid an N+1 lookup.
 */
@Service
public class UserQueryService {
    private static final Set<String> FILTERABLE_ROLES = Set.of("student", "teacher");
    private final JdbcTemplate jdbcTemplate;

    public UserQueryService(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public List<UserResponse> listUsers(String role) {
        String normalizedRole = normalizeRole(role);
        String sql = """
                SELECT u.id, u.username, u.display_name, r.code
                FROM users u
                LEFT JOIN user_roles ur ON ur.user_id = u.id
                LEFT JOIN roles r ON r.id = ur.role_id
                WHERE u.status = 'active'
                """
                + (normalizedRole == null ? "" : " AND EXISTS (SELECT 1 FROM user_roles ur2 JOIN roles r2 ON r2.id = ur2.role_id WHERE ur2.user_id = u.id AND r2.code = ?)")
                + " ORDER BY u.username";
        Object[] arguments = normalizedRole == null ? new Object[0] : new Object[]{normalizedRole};
        Map<Long, UserRow> usersById = new LinkedHashMap<>();
        jdbcTemplate.query(sql, (java.sql.ResultSet result) -> {
            long id = result.getLong("id");
            String username = result.getString("username");
            String displayName = result.getString("display_name");
            String roleCode = result.getString("code");
            UserRow row = usersById.get(id);
            if (row == null) {
                row = new UserRow(id, username, displayName);
                usersById.put(id, row);
            }
            if (roleCode != null && !row.roles.contains(roleCode)) {
                row.roles.add(roleCode);
            }
        }, arguments);
        List<UserResponse> users = new ArrayList<>(usersById.size());
        for (UserRow row : usersById.values()) {
            users.add(new UserResponse(row.id, row.username, row.displayName, List.copyOf(row.roles)));
        }
        return users;
    }

    private String normalizeRole(String role) {
        if (role == null || role.isBlank()) {
            return null;
        }
        String normalized = role.strip().toLowerCase(Locale.ROOT);
        if (!FILTERABLE_ROLES.contains(normalized)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "角色筛选无效，仅支持 student 或 teacher。");
        }
        return normalized;
    }

    private static final class UserRow {
        private final long id;
        private final String username;
        private final String displayName;
        private final List<String> roles = new ArrayList<>();

        private UserRow(long id, String username, String displayName) {
            this.id = id;
            this.username = username;
            this.displayName = displayName;
        }
    }
}
