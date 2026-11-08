package org.mathhub.courses;

import java.util.List;
import org.mathhub.api.LikePatterns;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;

@Service
public class CourseService {
    private static final String COURSE_SELECT = """
            SELECT DISTINCT c.id, c.code, c.title, c.description, c.owner_id, c.status
            FROM courses c LEFT JOIN course_members cm ON cm.course_id = c.id
            WHERE (c.owner_id = ? OR cm.user_id = ? OR ? = 1)
            """;
    private static final String COURSE_COUNT = """
            SELECT COUNT(DISTINCT c.id)
            FROM courses c LEFT JOIN course_members cm ON cm.course_id = c.id
            WHERE (c.owner_id = ? OR cm.user_id = ? OR ? = 1)
            """;

    private final JdbcTemplate jdbcTemplate;

    public CourseService(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public PageResponse<CourseView> listCourses(org.mathhub.auth.MathHubUserPrincipal user, PageQuery query,
                                                String keyword, String status) {
        int admin = user.getRoleCodes().contains("admin") ? 1 : 0;
        String filters = "";
        java.util.List<Object> arguments = new java.util.ArrayList<>();
        arguments.add(user.getId());
        arguments.add(user.getId());
        arguments.add(admin);
        if (keyword != null && !keyword.isBlank()) {
            filters += " AND (c.title LIKE ? OR c.code LIKE ? OR c.description LIKE ?)";
            String like = LikePatterns.contains(keyword);
            arguments.add(like);
            arguments.add(like);
            arguments.add(like);
        }
        if (status != null && !status.isBlank()) {
            filters += " AND c.status = ?";
            arguments.add(status.strip());
        }
        if (!query.paged()) {
            List<CourseView> items = jdbcTemplate.query(COURSE_SELECT + filters + " ORDER BY c.title ASC, c.id ASC",
                    (result, rowNumber) -> mapCourse(result), arguments.toArray());
            return PageResponse.legacy(items);
        }
        Long total = jdbcTemplate.queryForObject(COURSE_COUNT + filters, Long.class, arguments.toArray());
        java.util.List<Object> pageArguments = new java.util.ArrayList<>(arguments);
        pageArguments.add(query.size());
        pageArguments.add(query.offset());
        List<CourseView> items = jdbcTemplate.query(COURSE_SELECT + filters + " ORDER BY c.title ASC, c.id ASC LIMIT ? OFFSET ?",
                (result, rowNumber) -> mapCourse(result), pageArguments.toArray());
        return PageResponse.of(items, total == null ? 0 : total, query);
    }

    private CourseView mapCourse(java.sql.ResultSet result) throws java.sql.SQLException {
        return new CourseView(result.getLong("id"), result.getString("code"),
                result.getString("title"), result.getString("description"), result.getLong("owner_id"),
                result.getString("status"));
    }

    @Transactional
    public CourseView createCourse(CourseCreateRequest request, org.mathhub.auth.MathHubUserPrincipal user) {
        jdbcTemplate.update("INSERT INTO courses(code,title,description,owner_id,status) VALUES(?,?,?,?,'published')",
                request.code().strip(), request.title().strip(), request.description(), user.getId());
        return jdbcTemplate.queryForObject("SELECT id,code,title,description,owner_id,status FROM courses WHERE code=?",
                (r,n)->new CourseView(r.getLong("id"),r.getString("code"),r.getString("title"),r.getString("description"),r.getLong("owner_id"),r.getString("status")), request.code().strip());
    }

    public CourseView getCourse(long courseId) {
        try {
            return jdbcTemplate.queryForObject("""
                    SELECT id, code, title, description, owner_id, status
                    FROM courses WHERE id = ?
                    """, (result, rowNumber) -> new CourseView(
                    result.getLong("id"),
                    result.getString("code"),
                    result.getString("title"),
                    result.getString("description"),
                    result.getLong("owner_id"),
                    result.getString("status")), courseId);
        } catch (EmptyResultDataAccessException missingCourse) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "课程不存在。");
        }
    }

    @Transactional
    public CourseView updateCourse(long courseId, CourseUpdateRequest request) {
        int updated = jdbcTemplate.update(
                "UPDATE courses SET title = ?, description = ? WHERE id = ?",
                request.title().strip(), request.description(), courseId);
        if (updated == 0) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "课程不存在。");
        }
        return getCourse(courseId);
    }

    public record CourseView(long id, String code, String title, String description, long ownerId, String status) {}

    public record CourseUpdateRequest(
            @jakarta.validation.constraints.NotBlank
            @jakarta.validation.constraints.Size(max = 200) String title,
            @jakarta.validation.constraints.Size(max = 10000) String description) {}

    public record CourseCreateRequest(
            @jakarta.validation.constraints.NotBlank @jakarta.validation.constraints.Size(max=64) String code,
            @jakarta.validation.constraints.NotBlank @jakarta.validation.constraints.Size(max=200) String title,
            @jakarta.validation.constraints.Size(max=10000) String description) {}
}