package org.mathhub.profile;

import java.util.List;
import java.util.UUID;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

/**
 * Self-service profile and password management for the signed-in account.
 * Authorization is implicit: every method only ever touches the caller's own row.
 */
@Service
public class ProfileService {
    public static final int MIN_PASSWORD_LENGTH = 12;
    private static final int MAX_DISPLAY_NAME_LENGTH = 120;
    private static final int MAX_EMAIL_LENGTH = 255;

    private static final String PROFILE_SQL = """
            SELECT u.id, u.username, u.display_name, u.email, u.created_at,
                   (SELECT GROUP_CONCAT(r.code ORDER BY r.code)
                    FROM user_roles ur JOIN roles r ON r.id = ur.role_id
                    WHERE ur.user_id = u.id) AS role_codes
            FROM users u
            WHERE u.id = ?
            """;

    private final JdbcTemplate jdbc;
    private final PasswordEncoder passwordEncoder;

    public ProfileService(JdbcTemplate jdbc, PasswordEncoder passwordEncoder) {
        this.jdbc = jdbc;
        this.passwordEncoder = passwordEncoder;
    }

    public ProfileView find(long userId) {
        List<ProfileView> rows = jdbc.query(PROFILE_SQL, (result, rowNumber) -> new ProfileView(
                result.getLong("id"),
                result.getString("username"),
                result.getString("display_name"),
                result.getString("email"),
                ProfileView.parseRoles(result.getString("role_codes")),
                result.getTimestamp("created_at").toInstant().toString()), userId);
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "账号不存在。");
        }
        return rows.getFirst();
    }

    @Transactional
    public ProfileView update(long userId, String displayName, String email, long actorId) {
        String name = displayName == null ? "" : displayName.strip();
        if (name.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "显示名称不能为空。");
        }
        if (name.length() > MAX_DISPLAY_NAME_LENGTH) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "显示名称不能超过 120 个字符。");
        }
        String normalizedEmail = normalizeEmail(email);
        if (normalizedEmail != null && normalizedEmail.length() > MAX_EMAIL_LENGTH) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "邮箱不能超过 255 个字符。");
        }
        if (normalizedEmail != null && emailTaken(userId, normalizedEmail)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该邮箱已被其他账号使用。");
        }
        jdbc.update("UPDATE users SET display_name = ?, email = ? WHERE id = ?", name, normalizedEmail, userId);
        audit(actorId, "user.profile.updated", userId);
        return find(userId);
    }

    @Transactional
    public void changePassword(long userId, String currentPassword, String newPassword, long actorId) {
        List<String> hashes = jdbc.query("SELECT password_hash FROM users WHERE id = ?",
                (result, rowNumber) -> result.getString("password_hash"), userId);
        if (hashes.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "账号不存在。");
        }
        String storedHash = hashes.getFirst();
        if (currentPassword == null || !passwordEncoder.matches(currentPassword, storedHash)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "当前密码不正确。");
        }
        if (newPassword == null || newPassword.length() < MIN_PASSWORD_LENGTH) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "新密码至少需要 12 个字符。");
        }
        if (passwordEncoder.matches(newPassword, storedHash)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "新密码不能与当前密码相同。");
        }
        jdbc.update("UPDATE users SET password_hash = ? WHERE id = ?",
                passwordEncoder.encode(newPassword), userId);
        audit(actorId, "user.password.changed", userId);
    }

    private boolean emailTaken(long userId, String email) {
        return Boolean.TRUE.equals(jdbc.queryForObject(
                "SELECT EXISTS(SELECT 1 FROM users WHERE email IS NOT NULL AND LOWER(email) = LOWER(?) AND id <> ?)",
                Boolean.class, email, userId));
    }

    private String normalizeEmail(String email) {
        if (email == null) {
            return null;
        }
        String value = email.strip();
        return value.isEmpty() ? null : value;
    }

    private void audit(long actorId, String action, long userId) {
        jdbc.update("INSERT INTO audit_logs(actor_id, action, target_type, target_id, trace_id) VALUES(?, ?, 'user', ?, ?)",
                actorId, action, userId, UUID.randomUUID().toString());
    }
}
