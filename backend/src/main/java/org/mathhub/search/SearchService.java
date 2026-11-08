package org.mathhub.search;

import java.util.List;
import java.util.Set;
import org.mathhub.api.LikePatterns;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

@Service
public class SearchService {
    private static final Set<String> TYPES = Set.of("course", "resource", "competition", "tool", "node");
    private final JdbcTemplate jdbc;

    public SearchService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public SearchResult search(String rawQuery, String type, int limit, MathHubUserPrincipal user) {
        int safeLimit = validateLimit(limit);
        String query = rawQuery == null ? "" : rawQuery.strip();
        if (query.length() > 100) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "搜索关键词不能超过 100 个字符。");
        }
        String selected = type == null || type.isBlank() ? null : type.strip();
        if (selected != null && !TYPES.contains(selected)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "搜索类型无效。");
        }
        if (query.isEmpty()) {
            return new SearchResult("", List.of(), List.of(), List.of(), List.of(), List.of());
        }
        boolean all = selected == null;
        boolean admin = user.getRoleCodes().contains("admin");
        String like = LikePatterns.contains(query);
        return new SearchResult(query,
                all || "course".equals(selected) ? courses(like, safeLimit, user, admin) : List.of(),
                all || "resource".equals(selected) ? resources(like, safeLimit, user, admin) : List.of(),
                all || "competition".equals(selected) ? competitions(like, safeLimit) : List.of(),
                all || "tool".equals(selected) ? tools(like, safeLimit) : List.of(),
                all || "node".equals(selected) ? nodes(like, safeLimit, user, admin) : List.of());
    }

    public List<ResourceHit> latestResources(int limit, MathHubUserPrincipal user) {
        int safeLimit = validateLimit(limit);
        boolean admin = user.getRoleCodes().contains("admin");
        return jdbc.query("""
                SELECT DISTINCT r.id, r.course_id, c.title AS course_title, r.title, r.mime_type, r.created_at
                FROM resources r
                JOIN courses c ON c.id = r.course_id
                LEFT JOIN course_members cm ON cm.course_id = c.id
                WHERE r.status = 'published'
                  AND (c.owner_id = ? OR cm.user_id = ? OR ? = 1)
                ORDER BY r.created_at DESC, r.id DESC
                LIMIT ?
                """, (result, row) -> new ResourceHit(
                result.getLong("id"), result.getLong("course_id"), result.getString("course_title"),
                result.getString("title"), result.getString("mime_type"),
                result.getTimestamp("created_at").toInstant().toString()),
                user.getId(), user.getId(), admin ? 1 : 0, safeLimit);
    }

    private List<CourseHit> courses(String like, int limit, MathHubUserPrincipal user, boolean admin) {
        return jdbc.query("""
                SELECT DISTINCT c.id, c.code, c.title, c.description
                FROM courses c LEFT JOIN course_members cm ON cm.course_id = c.id
                WHERE (c.owner_id = ? OR cm.user_id = ? OR ? = 1)
                  AND (c.title LIKE ? OR c.code LIKE ? OR c.description LIKE ?)
                ORDER BY c.title ASC, c.id ASC
                LIMIT ?
                """, (result, row) -> new CourseHit(result.getLong("id"), result.getString("code"),
                result.getString("title"), result.getString("description")),
                user.getId(), user.getId(), admin ? 1 : 0, like, like, like, limit);
    }

    private List<ResourceHit> resources(String like, int limit, MathHubUserPrincipal user, boolean admin) {
        return jdbc.query("""
                SELECT DISTINCT r.id, r.course_id, c.title AS course_title, r.title, r.mime_type, r.created_at
                FROM resources r
                JOIN courses c ON c.id = r.course_id
                LEFT JOIN course_members cm ON cm.course_id = c.id
                WHERE r.status = 'published'
                  AND (c.owner_id = ? OR cm.user_id = ? OR ? = 1)
                  AND (r.title LIKE ? OR c.title LIKE ?)
                ORDER BY r.created_at DESC, r.id DESC
                LIMIT ?
                """, (result, row) -> new ResourceHit(
                result.getLong("id"), result.getLong("course_id"), result.getString("course_title"),
                result.getString("title"), result.getString("mime_type"),
                result.getTimestamp("created_at").toInstant().toString()),
                user.getId(), user.getId(), admin ? 1 : 0, like, like, limit);
    }

    private List<CompetitionHit> competitions(String like, int limit) {
        return jdbc.query("""
                SELECT slug, name, organizer, summary FROM competitions
                WHERE status = 'published' AND (name LIKE ? OR organizer LIKE ? OR summary LIKE ?)
                ORDER BY name ASC LIMIT ?
                """, (result, row) -> new CompetitionHit(result.getString("slug"), result.getString("name"),
                result.getString("organizer"), result.getString("summary")), like, like, like, limit);
    }

    private List<ToolHit> tools(String like, int limit) {
        return jdbc.query("""
                SELECT slug, name, category, summary FROM tools
                WHERE is_published = TRUE AND (name LIKE ? OR category LIKE ? OR summary LIKE ?)
                ORDER BY sort_order ASC, name ASC LIMIT ?
                """, (result, row) -> new ToolHit(result.getString("slug"), result.getString("name"),
                result.getString("category"), result.getString("summary")), like, like, like, limit);
    }

    private List<NodeHit> nodes(String like, int limit, MathHubUserPrincipal user, boolean admin) {
        return jdbc.query("""
                SELECT DISTINCT n.id, n.node_type, n.name, n.course_id, c.title AS course_title
                FROM knowledge_nodes n
                LEFT JOIN courses c ON c.id = n.course_id
                LEFT JOIN course_members cm ON cm.course_id = c.id
                WHERE n.status = 'published'
                  AND (n.course_id IS NULL OR c.owner_id = ? OR cm.user_id = ? OR ? = 1)
                  AND (n.name LIKE ? OR n.description LIKE ?)
                ORDER BY n.name ASC, n.id ASC
                LIMIT ?
                """, (result, row) -> new NodeHit(result.getLong("id"), result.getString("node_type"),
                result.getString("name"), result.getObject("course_id", Long.class), result.getString("course_title")),
                user.getId(), user.getId(), admin ? 1 : 0, like, like, limit);
    }

    private int validateLimit(int limit) {
        if (limit < 1 || limit > 20) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "limit 必须在 1 到 20 之间。");
        }
        return limit;
    }

    public record SearchResult(String query, List<CourseHit> courses, List<ResourceHit> resources,
                               List<CompetitionHit> competitions, List<ToolHit> tools, List<NodeHit> nodes) {
    }

    public record CourseHit(long id, String code, String title, String description) {
    }

    public record ResourceHit(long id, long courseId, String courseTitle, String title, String mimeType,
                              String createdAt) {
    }

    public record CompetitionHit(String slug, String name, String organizer, String summary) {
    }

    public record ToolHit(String slug, String name, String category, String summary) {
    }

    public record NodeHit(long id, String nodeType, String name, Long courseId, String courseTitle) {
    }
}