package org.mathhub.admin;

import java.sql.PreparedStatement;
import java.sql.Statement;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.UserResponse;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

@Service
public class AdminUserService {
    private static final Set<String> ROLE_CODES = Set.of("student", "teacher", "admin");
    private static final Set<String> STATUS_CODES = Set.of("active", "disabled");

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
    public UserResponse create(AdminUserController.CreateUserRequest request, MathHubUserPrincipal actor) {
        String username = request.username().strip().toLowerCase(Locale.ROOT);
        String email = request.email() == null || request.email().isBlank()
                ? null
                : request.email().strip().toLowerCase(Locale.ROOT);
        Set<String> roleCodes = normalizeRoles(request.roles());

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

        replaceRoles(userId, roleCodes);
        audit(actor, "user.created", userId);

        UserDetails user = userDetailsService.loadUserByUsername(username);
        return UserResponse.from((MathHubUserPrincipal) user);
    }

    public PageResponse<AdminUserView> list(PageQuery query) {
        if (!query.paged()) {
            return PageResponse.legacy(loadUsers(null, allRoles()));
        }
        Long total = jdbcTemplate.queryForObject("SELECT COUNT(*) FROM users", Long.class);
        List<Long> ids = jdbcTemplate.queryForList(
                "SELECT id FROM users ORDER BY id ASC LIMIT ? OFFSET ?", Long.class,
                query.size(), query.offset());
        return PageResponse.of(loadUsers(ids, rolesFor(ids)), total == null ? 0 : total, query);
    }

    private List<AdminUserView> loadUsers(List<Long> ids, Map<Long, List<String>> rolesByUser) {
        if (ids != null && ids.isEmpty()) return List.of();
        String sql = """
                SELECT id, username, email, display_name, status, created_at
                FROM users
                """;
        Object[] arguments;
        if (ids == null) {
            sql += " ORDER BY id ASC";
            arguments = new Object[0];
        } else {
            sql += " WHERE id IN (" + String.join(",", Collections.nCopies(ids.size(), "?")) + ") ORDER BY id ASC";
            arguments = ids.toArray();
        }
        return jdbcTemplate.query(sql, (result, row) -> new AdminUserView(
                result.getLong("id"), result.getString("username"), result.getString("email"),
                result.getString("display_name"), result.getString("status"),
                List.copyOf(rolesByUser.getOrDefault(result.getLong("id"), List.of())),
                result.getTimestamp("created_at").toInstant().toString()), arguments);
    }

    private Map<Long, List<String>> allRoles() {
        Map<Long, List<String>> rolesByUser = new HashMap<>();
        jdbcTemplate.query("SELECT ur.user_id, r.code FROM user_roles ur JOIN roles r ON r.id = ur.role_id",
                result -> {
                    rolesByUser.computeIfAbsent(result.getLong("user_id"), key -> new ArrayList<>())
                            .add(result.getString("code"));
                });
        return rolesByUser;
    }

    private Map<Long, List<String>> rolesFor(List<Long> ids) {
        if (ids.isEmpty()) return Map.of();
        String placeholders = String.join(",", Collections.nCopies(ids.size(), "?"));
        Map<Long, List<String>> rolesByUser = new HashMap<>();
        jdbcTemplate.query(
                "SELECT ur.user_id, r.code FROM user_roles ur JOIN roles r ON r.id = ur.role_id "
                        + "WHERE ur.user_id IN (" + placeholders + ") ORDER BY r.code",
                result -> {
                    rolesByUser.computeIfAbsent(result.getLong("user_id"), key -> new ArrayList<>())
                            .add(result.getString("code"));
                },
                ids.toArray());
        return rolesByUser;
    }

    @Transactional
    public AdminUserView updateStatus(long userId, String status, MathHubUserPrincipal actor) {
        AdminUserView target = view(userId);
        String normalized = status == null ? "" : status.strip().toLowerCase(Locale.ROOT);
        if (!STATUS_CODES.contains(normalized)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "账号状态无效。");
        }
        if (normalized.equals(target.status())) {
            return target;
        }
        if ("disabled".equals(normalized)) {
            if (userId == actor.getId()) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "不能停用当前登录账号。");
            }
            if (target.roles().contains("admin") && activeAdminCount(userId) == 0) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "至少要保留一个启用状态的管理员账号。");
            }
        }
        jdbcTemplate.update("UPDATE users SET status = ? WHERE id = ?", normalized, userId);
        audit(actor, "user.status." + normalized, userId);
        return view(userId);
    }

    @Transactional
    public AdminUserView updateRoles(long userId, List<String> roles, MathHubUserPrincipal actor) {
        AdminUserView target = view(userId);
        Set<String> roleCodes = normalizeRoles(roles);
        if (userId == actor.getId() && !roleCodes.contains("admin")) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "不能移除自己的管理员角色。");
        }
        if ("active".equals(target.status())
                && target.roles().contains("admin")
                && !roleCodes.contains("admin")
                && activeAdminCount(userId) == 0) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "至少要保留一个启用状态的管理员账号。");
        }
        replaceRoles(userId, roleCodes);
        audit(actor, "user.roles.updated", userId);
        return view(userId);
    }

    @Transactional
    public void resetPassword(long userId, String rawPassword, MathHubUserPrincipal actor) {
        view(userId);
        jdbcTemplate.update("UPDATE users SET password_hash = ? WHERE id = ?",
                passwordEncoder.encode(rawPassword), userId);
        audit(actor, "user.password.reset", userId);
    }

    public AdminUserView view(long userId) {
        List<String> roles = jdbcTemplate.query(
                "SELECT r.code FROM user_roles ur JOIN roles r ON r.id = ur.role_id WHERE ur.user_id = ? ORDER BY r.code",
                (result, row) -> result.getString("code"), userId);
        try {
            return jdbcTemplate.queryForObject("""
                    SELECT id, username, email, display_name, status, created_at FROM users WHERE id = ?
                    """, (result, row) -> new AdminUserView(result.getLong("id"), result.getString("username"),
                    result.getString("email"), result.getString("display_name"), result.getString("status"),
                    List.copyOf(roles), result.getTimestamp("created_at").toInstant().toString()), userId);
        } catch (EmptyResultDataAccessException missing) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "账号不存在。");
        }
    }

    private Set<String> normalizeRoles(List<String> roles) {
        if (roles == null || roles.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "至少选择一个角色。");
        }
        Set<String> roleCodes = new LinkedHashSet<>();
        for (String roleCode : roles) {
            String normalizedRole = roleCode == null ? "" : roleCode.strip().toLowerCase(Locale.ROOT);
            if (!ROLE_CODES.contains(normalizedRole)) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "角色代码无效。");
            }
            roleCodes.add(normalizedRole);
        }
        return roleCodes;
    }

    private void replaceRoles(long userId, Set<String> roleCodes) {
        jdbcTemplate.update("DELETE FROM user_roles WHERE user_id = ?", userId);
        for (String roleCode : roleCodes) {
            Long roleId = jdbcTemplate.query(
                    "SELECT id FROM roles WHERE code = ?",
                    result -> result.next() ? result.getLong("id") : null,
                    roleCode);
            if (roleId == null) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "指定的角色尚未配置。");
            }
            jdbcTemplate.update("INSERT INTO user_roles(user_id,role_id) VALUES (?,?)", userId, roleId);
        }
    }

    private long activeAdminCount(long excludingUserId) {
        Long count = jdbcTemplate.queryForObject("""
                SELECT COUNT(*) FROM users u
                JOIN user_roles ur ON ur.user_id = u.id
                JOIN roles r ON r.id = ur.role_id
                WHERE r.code = 'admin' AND u.status = 'active' AND u.id <> ?
                """, Long.class, excludingUserId);
        return count == null ? 0 : count;
    }

    private void audit(MathHubUserPrincipal actor, String action, long targetId) {
        jdbcTemplate.update("""
                INSERT INTO audit_logs(actor_id, action, target_type, target_id, trace_id)
                VALUES (?, ?, 'user', ?, ?)
                """, actor == null ? null : actor.getId(), action, targetId, UUID.randomUUID().toString());
    }

    public record AdminUserView(long id, String username, String email, String displayName, String status,
            List<String> roles, String createdAt) {
    }
}
