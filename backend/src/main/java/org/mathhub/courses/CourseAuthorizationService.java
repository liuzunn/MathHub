package org.mathhub.courses;

import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.Authentication;
import org.springframework.stereotype.Component;

@Component("courseAuthorization")
public class CourseAuthorizationService {
    private final JdbcTemplate jdbcTemplate;

    public CourseAuthorizationService(JdbcTemplate jdbcTemplate) {
        this.jdbcTemplate = jdbcTemplate;
    }

    public boolean canReadCourse(Authentication authentication, long courseId) {
        if (!isMathHubUser(authentication)) {
            return false;
        }
        MathHubUserPrincipal principal = (MathHubUserPrincipal) authentication.getPrincipal();
        if (principal.getRoleCodes().contains("admin")) {
            return courseExists(courseId);
        }
        return Boolean.TRUE.equals(jdbcTemplate.queryForObject("""
                SELECT EXISTS (
                    SELECT 1 FROM courses c
                    WHERE c.id = ? AND (
                        c.owner_id = ? OR EXISTS (
                            SELECT 1 FROM course_members cm
                            WHERE cm.course_id = c.id AND cm.user_id = ?
                        )
                    )
                )
                """, Boolean.class, courseId, principal.getId(), principal.getId()));
    }

    public boolean canManageCourse(Authentication authentication, long courseId) {
        if (!isMathHubUser(authentication)) {
            return false;
        }
        MathHubUserPrincipal principal = (MathHubUserPrincipal) authentication.getPrincipal();
        if (principal.getRoleCodes().contains("admin")) {
            return courseExists(courseId);
        }
        if (!principal.getRoleCodes().contains("teacher")) {
            return false;
        }
        return Boolean.TRUE.equals(jdbcTemplate.queryForObject("""
                SELECT EXISTS (
                    SELECT 1 FROM courses c
                    WHERE c.id = ? AND (
                        c.owner_id = ? OR EXISTS (
                            SELECT 1 FROM course_members cm
                            WHERE cm.course_id = c.id AND cm.user_id = ? AND cm.member_role = 'teacher'
                        )
                    )
                )
                """, Boolean.class, courseId, principal.getId(), principal.getId()));
    }

    private boolean courseExists(long courseId) {
        return Boolean.TRUE.equals(jdbcTemplate.queryForObject(
                "SELECT EXISTS(SELECT 1 FROM courses WHERE id = ?)", Boolean.class, courseId));
    }

    private boolean isMathHubUser(Authentication authentication) {
        return authentication != null
                && authentication.isAuthenticated()
                && authentication.getPrincipal() instanceof MathHubUserPrincipal;
    }
}
