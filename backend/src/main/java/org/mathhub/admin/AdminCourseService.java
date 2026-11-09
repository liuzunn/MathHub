package org.mathhub.admin;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;
import org.mathhub.api.LikePatterns;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

/**
 * Cross-course authorization console for administrators: every course in one list, with its owner
 * and member count, plus ownership transfer. Member add/remove reuses the course endpoints because
 * {@code courseAuthorization.canManageCourse} already grants admins access to any existing course.
 */
@Service
public class AdminCourseService {
    private static final String COURSE_SELECT = """
            SELECT c.id, c.code, c.title, c.owner_id, c.status, c.created_at,
                   u.username AS owner_username, u.display_name AS owner_display_name,
                   (SELECT COUNT(*) FROM course_members cm WHERE cm.course_id = c.id) AS member_count
            FROM courses c
            JOIN users u ON u.id = c.owner_id
            """;

    private final JdbcTemplate jdbc;

    public AdminCourseService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public PageResponse<AdminCourseView> list(PageQuery query, String keyword, String status) {
        StringBuilder where = new StringBuilder(" WHERE 1 = 1");
        List<Object> arguments = new ArrayList<>();
        if (keyword != null && !keyword.isBlank()) {
            where.append(" AND (c.title LIKE ? OR c.code LIKE ?)");
            String like = LikePatterns.contains(keyword);
            arguments.add(like);
            arguments.add(like);
        }
        if (status != null && !status.isBlank()) {
            where.append(" AND c.status = ?");
            arguments.add(status.strip());
        }
        if (!query.paged()) {
            List<AdminCourseView> items = jdbc.query(
                    COURSE_SELECT + where + " ORDER BY c.title ASC, c.id ASC",
                    (result, rowNumber) -> map(result), arguments.toArray());
            return PageResponse.legacy(items);
        }
        Long total = jdbc.queryForObject("SELECT COUNT(*) FROM courses c" + where, Long.class, arguments.toArray());
        List<Object> pageArguments = new ArrayList<>(arguments);
        pageArguments.add(query.size());
        pageArguments.add(query.offset());
        List<AdminCourseView> items = jdbc.query(
                COURSE_SELECT + where + " ORDER BY c.title ASC, c.id ASC LIMIT ? OFFSET ?",
                (result, rowNumber) -> map(result), pageArguments.toArray());
        return PageResponse.of(items, total == null ? 0 : total, query);
    }

    public AdminCourseView find(long courseId) {
        List<AdminCourseView> rows = jdbc.query(COURSE_SELECT + " WHERE c.id = ?",
                (result, rowNumber) -> map(result), courseId);
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "课程不存在。");
        }
        return rows.getFirst();
    }

    @Transactional
    public AdminCourseView changeOwner(long courseId, long userId, long actorId) {
        AdminCourseView current = find(courseId);
        if (current.ownerId() == userId) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该用户已是课程负责人。");
        }
        boolean eligible = Boolean.TRUE.equals(jdbc.queryForObject("""
                SELECT EXISTS(
                    SELECT 1 FROM users u
                    JOIN user_roles ur ON ur.user_id = u.id
                    JOIN roles r ON r.id = ur.role_id
                    WHERE u.id = ? AND u.status = 'active' AND r.code IN ('teacher', 'admin'))
                """, Boolean.class, userId));
        if (!eligible) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "该用户不是可担任负责人的在用教师或管理员。");
        }
        jdbc.update("UPDATE courses SET owner_id = ? WHERE id = ?", userId, courseId);
        jdbc.update("INSERT INTO audit_logs(actor_id, action, target_type, target_id, trace_id) VALUES(?, 'course.owner.changed', 'course', ?, ?)",
                actorId, courseId, UUID.randomUUID().toString());
        return find(courseId);
    }

    private AdminCourseView map(java.sql.ResultSet result) throws java.sql.SQLException {
        return new AdminCourseView(
                result.getLong("id"),
                result.getString("code"),
                result.getString("title"),
                result.getLong("owner_id"),
                result.getString("owner_username"),
                result.getString("owner_display_name"),
                result.getString("status"),
                result.getLong("member_count"),
                result.getTimestamp("created_at").toInstant().toString());
    }

    public record AdminCourseView(
            long id,
            String code,
            String title,
            long ownerId,
            String ownerUsername,
            String ownerDisplayName,
            String status,
            long memberCount,
            String createdAt) {}
}
