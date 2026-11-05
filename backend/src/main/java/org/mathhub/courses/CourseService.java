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
}
