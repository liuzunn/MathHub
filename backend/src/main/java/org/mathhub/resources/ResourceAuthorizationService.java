package org.mathhub.resources;

import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.Authentication;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ResponseStatusException;
import static org.springframework.http.HttpStatus.NOT_FOUND;

@Component("resourceAuthorization")
public class ResourceAuthorizationService {
    private final JdbcTemplate jdbc;
    public ResourceAuthorizationService(JdbcTemplate jdbc) { this.jdbc=jdbc; }
    public long courseId(long resourceId) {
        try { return jdbc.queryForObject("SELECT course_id FROM resources WHERE id=?",Long.class,resourceId); }
        catch (org.springframework.dao.EmptyResultDataAccessException e) { throw new ResponseStatusException(NOT_FOUND,"资源不存在。"); }
    }
    public boolean canRead(Authentication auth,long resourceId) {
        if (auth==null || !(auth.getPrincipal() instanceof MathHubUserPrincipal user)) return false;
        return Boolean.TRUE.equals(jdbc.queryForObject("SELECT EXISTS(SELECT 1 FROM resources r LEFT JOIN course_members cm ON cm.course_id=r.course_id AND cm.user_id=? LEFT JOIN courses c ON c.id=r.course_id WHERE r.id=? AND (r.uploader_id=? OR ?=1 OR (r.status='published' AND (r.visibility='public' OR cm.user_id IS NOT NULL OR c.owner_id=?))))",Boolean.class,user.getId(),resourceId,user.getId(),user.getRoleCodes().contains("admin")?1:0,user.getId()));
    }
}
