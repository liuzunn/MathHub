package org.mathhub.courses;

import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

/**
 * Manages the course_members join table used to assign students and teachers to a course.
 * Authorization is enforced at the controller layer with @courseAuthorization.canManageCourse.
 */
@Service
public class CourseMemberService {
    private static final Set<String> MEMBER_ROLES = Set.of("student", "teacher");
    private final JdbcTemplate jdbc;

    public CourseMemberService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public List<CourseMemberView> listMembers(long courseId) {
        return jdbc.query("""
                SELECT cm.user_id, u.username, u.display_name, cm.member_role
                FROM course_members cm
                JOIN users u ON u.id = cm.user_id
                WHERE cm.course_id = ?
                ORDER BY cm.member_role, u.username
                """, (result, rowNumber) -> new CourseMemberView(
                result.getLong("user_id"),
                result.getString("username"),
                result.getString("display_name"),
                result.getString("member_role")), courseId);
    }

    @Transactional
    public CourseMemberView addMember(long courseId, long userId, String memberRole, MathHubUserPrincipal actor) {
        String role = normalizeRole(memberRole);
        if (!exists("SELECT EXISTS(SELECT 1 FROM courses WHERE id = ?)", courseId)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "课程不存在。");
        }
        if (!exists("SELECT EXISTS(SELECT 1 FROM users WHERE id = ? AND status = 'active')", userId)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "用户不存在或已停用。");
        }
        if (!exists("SELECT EXISTS(SELECT 1 FROM user_roles ur JOIN roles r ON r.id = ur.role_id WHERE ur.user_id = ? AND r.code = ?)", userId, role)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "该用户没有对应的课程角色。");
        }
        if (exists("SELECT EXISTS(SELECT 1 FROM course_members WHERE course_id = ? AND user_id = ?)", courseId, userId)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该用户已在课程中。");
        }
        try {
            jdbc.update("INSERT INTO course_members(course_id,user_id,member_role) VALUES(?,?,?)", courseId, userId, role);
        } catch (DuplicateKeyException alreadyMember) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该用户已在课程中。");
        }
        audit(actor.getId(), "course.member.added", courseId);
        return jdbc.queryForObject("SELECT username, display_name FROM users WHERE id = ?",
                (result, rowNumber) -> new CourseMemberView(userId, result.getString("username"),
                        result.getString("display_name"), role), userId);
    }

    @Transactional
    public void removeMember(long courseId, long userId, MathHubUserPrincipal actor) {
        int deleted = jdbc.update("DELETE FROM course_members WHERE course_id = ? AND user_id = ?", courseId, userId);
        if (deleted == 0) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "该用户不是课程成员。");
        }
        audit(actor.getId(), "course.member.removed", courseId);
    }

    private String normalizeRole(String memberRole) {
        String role = memberRole == null ? "" : memberRole.strip().toLowerCase(Locale.ROOT);
        if (!MEMBER_ROLES.contains(role)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "成员角色无效，仅支持 student 或 teacher。");
        }
        return role;
    }

    private boolean exists(String sql, Object... args) {
        return Boolean.TRUE.equals(jdbc.queryForObject(sql, Boolean.class, args));
    }

    private void audit(long actorId, String action, long courseId) {
        jdbc.update("INSERT INTO audit_logs(actor_id, action, target_type, target_id, trace_id) VALUES(?, ?, 'course', ?, ?)",
                actorId, action, courseId, java.util.UUID.randomUUID().toString());
    }

    public record CourseMemberView(long userId, String username, String displayName, String memberRole) {}

    public record AddMemberRequest(
            @jakarta.validation.constraints.NotNull
            @jakarta.validation.constraints.Positive Long userId,
            @jakarta.validation.constraints.NotBlank
            @jakarta.validation.constraints.Size(max = 20) String memberRole) {}
}
