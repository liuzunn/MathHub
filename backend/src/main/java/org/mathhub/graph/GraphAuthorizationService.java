package org.mathhub.graph;

import java.util.List;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.courses.CourseAuthorizationService;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.Authentication;
import org.springframework.stereotype.Component;

/**
 * Guards graph writes. Reads and writes always stay inside a course the caller can read or manage;
 * nodes without a course are global and therefore restricted to administrators.
 */
@Component("graphAuthorization")
public class GraphAuthorizationService {
    private final JdbcTemplate jdbcTemplate;
    private final CourseAuthorizationService courseAuthorization;

    public GraphAuthorizationService(JdbcTemplate jdbcTemplate, CourseAuthorizationService courseAuthorization) {
        this.jdbcTemplate = jdbcTemplate;
        this.courseAuthorization = courseAuthorization;
    }

    public boolean canReadGraph(Authentication authentication, long courseId) {
        return courseAuthorization.canReadCourse(authentication, courseId);
    }

    public boolean canManageCourseOrGlobal(Authentication authentication, Long courseId) {
        MathHubUserPrincipal principal = principal(authentication);
        if (principal == null) {
            return false;
        }
        if (principal.getRoleCodes().contains("admin")) {
            return courseId == null || courseExists(courseId);
        }
        return courseId != null && courseAuthorization.canManageCourse(authentication, courseId);
    }

    public boolean canManageNode(Authentication authentication, long nodeId) {
        List<Long> rows = jdbcTemplate.query("SELECT course_id FROM knowledge_nodes WHERE id = ?",
                (result, row) -> (Long) result.getObject("course_id", Long.class), nodeId);
        if (rows.isEmpty()) {
            return false;
        }
        Long courseId = rows.get(0);
        return courseId == null ? isAdmin(authentication) : courseAuthorization.canManageCourse(authentication, courseId);
    }

    public boolean canManageEdge(Authentication authentication, long edgeId) {
        List<Long> rows = jdbcTemplate.query("SELECT source_node_id FROM knowledge_edges WHERE id = ?",
                (result, row) -> result.getLong(1), edgeId);
        return !rows.isEmpty() && canManageNode(authentication, rows.get(0));
    }

    public boolean canManageEdgeRequest(Authentication authentication, long sourceNodeId, long targetNodeId) {
        return canManageNode(authentication, sourceNodeId) && canManageNode(authentication, targetNodeId);
    }

    public boolean canLinkResource(Authentication authentication, long nodeId, long resourceId) {
        if (!canManageNode(authentication, nodeId)) {
            return false;
        }
        List<Long> resourceRows = jdbcTemplate.query("SELECT course_id FROM resources WHERE id = ?",
                (result, row) -> (Long) result.getObject("course_id", Long.class), resourceId);
        if (resourceRows.isEmpty()) {
            return false;
        }
        Long resourceCourseId = resourceRows.get(0);
        if (resourceCourseId == null) {
            return isAdmin(authentication);
        }
        if (!courseAuthorization.canManageCourse(authentication, resourceCourseId)) {
            return false;
        }
        List<Long> nodeRows = jdbcTemplate.query("SELECT course_id FROM knowledge_nodes WHERE id = ?",
                (result, row) -> (Long) result.getObject("course_id", Long.class), nodeId);
        Long nodeCourseId = nodeRows.isEmpty() ? null : nodeRows.get(0);
        return nodeCourseId == null || nodeCourseId.equals(resourceCourseId);
    }

    private boolean isAdmin(Authentication authentication) {
        MathHubUserPrincipal principal = principal(authentication);
        return principal != null && principal.getRoleCodes().contains("admin");
    }

    private boolean courseExists(long courseId) {
        return Boolean.TRUE.equals(jdbcTemplate.queryForObject(
                "SELECT EXISTS(SELECT 1 FROM courses WHERE id = ?)", Boolean.class, courseId));
    }

    private MathHubUserPrincipal principal(Authentication authentication) {
        if (authentication == null || !authentication.isAuthenticated()
                || !(authentication.getPrincipal() instanceof MathHubUserPrincipal principal)) {
            return null;
        }
        return principal;
    }
}
