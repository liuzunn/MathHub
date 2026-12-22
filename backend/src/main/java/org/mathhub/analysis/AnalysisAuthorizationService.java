package org.mathhub.analysis;

import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.courses.CourseAuthorizationService;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.Authentication;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ResponseStatusException;

import static org.springframework.http.HttpStatus.NOT_FOUND;

/**
 * Object-level authorization for analysis datasets and runs (SpEL bean, same style as the
 * resource/course guards). A dataset is readable by its uploader, by administrators, and by
 * anyone who can read the owning course; deletion additionally needs course management.
 * Missing and unauthorized objects both answer 404 so dataset existence never leaks.
 */
@Component("analysisAuthorization")
public class AnalysisAuthorizationService {
    private static final String OWNER_SQL =
            "SELECT uploader_id, course_id FROM analysis_datasets WHERE id = ?";

    private final JdbcTemplate jdbc;
    private final CourseAuthorizationService courseAuthorization;

    public AnalysisAuthorizationService(JdbcTemplate jdbc, CourseAuthorizationService courseAuthorization) {
        this.jdbc = jdbc;
        this.courseAuthorization = courseAuthorization;
    }

    /** Owning course, or null for a personal dataset; 404 when the dataset does not exist. */
    public Long courseId(long datasetId) {
        return owner(datasetId).courseId();
    }

    public boolean canRead(Authentication authentication, long datasetId) {
        return canAccess(authentication, datasetId, false);
    }

    public boolean canManage(Authentication authentication, long datasetId) {
        return canAccess(authentication, datasetId, true);
    }

    /** Run-level read check, resolved through run -> dataset. */
    public boolean canReadRun(Authentication authentication, long runId) {
        return canRead(authentication, datasetIdOfRun(runId));
    }

    private boolean canAccess(Authentication authentication, long datasetId, boolean manage) {
        MathHubUserPrincipal user = principal(authentication);
        if (user == null) {
            return false;
        }
        DatasetOwner owner = owner(datasetId);
        if (owner.uploaderId() == user.getId() || user.getRoleCodes().contains("admin")) {
            return true;
        }
        if (owner.courseId() != null) {
            boolean allowed = manage
                    ? courseAuthorization.canManageCourse(authentication, owner.courseId())
                    : courseAuthorization.canReadCourse(authentication, owner.courseId());
            if (allowed) {
                return true;
            }
        }
        throw new ResponseStatusException(NOT_FOUND, "数据集不存在。");
    }

    private DatasetOwner owner(long datasetId) {
        try {
            return jdbc.queryForObject(OWNER_SQL, (result, row) -> new DatasetOwner(
                    result.getLong("uploader_id"), result.getObject("course_id", Long.class)), datasetId);
        } catch (EmptyResultDataAccessException exception) {
            throw new ResponseStatusException(NOT_FOUND, "数据集不存在。");
        }
    }

    private long datasetIdOfRun(long runId) {
        try {
            Long datasetId = jdbc.queryForObject(
                    "SELECT dataset_id FROM analysis_runs WHERE id = ?", Long.class, runId);
            if (datasetId == null) {
                throw new ResponseStatusException(NOT_FOUND, "分析记录不存在。");
            }
            return datasetId;
        } catch (EmptyResultDataAccessException exception) {
            throw new ResponseStatusException(NOT_FOUND, "分析记录不存在。");
        }
    }

    private MathHubUserPrincipal principal(Authentication authentication) {
        if (authentication == null || !authentication.isAuthenticated()
                || !(authentication.getPrincipal() instanceof MathHubUserPrincipal principal)) {
            return null;
        }
        return principal;
    }

    record DatasetOwner(long uploaderId, Long courseId) {
    }
}
