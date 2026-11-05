package org.mathhub.courses;

import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;

@Service
public class CourseService {
    private final JdbcTemplate jdbcTemplate;

    public CourseService(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public java.util.List<CourseView> listCourses(org.mathhub.auth.MathHubUserPrincipal user) {
        return jdbcTemplate.query("""
                SELECT DISTINCT c.id, c.code, c.title, c.description, c.owner_id, c.status
                FROM courses c LEFT JOIN course_members cm ON cm.course_id = c.id
                WHERE c.owner_id = ? OR cm.user_id = ? OR ? = 1
                ORDER BY c.title
                """, (result, rowNumber) -> new CourseView(result.getLong("id"), result.getString("code"),
                result.getString("title"), result.getString("description"), result.getLong("owner_id"),
                result.getString("status")), user.getId(), user.getId(), user.getRoleCodes().contains("admin") ? 1 : 0);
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
