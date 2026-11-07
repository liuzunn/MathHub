package org.mathhub.insights;

import java.util.List;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

@Service
public class TeacherFeedbackService {
    private final JdbcTemplate jdbc;

    public TeacherFeedbackService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public Summary summary(MathHubUserPrincipal user) {
        boolean admin = user.getRoleCodes().contains("admin");
        List<CourseRef> courses = jdbc.query("""
                SELECT DISTINCT c.id, c.code, c.title
                FROM courses c
                LEFT JOIN course_members cm
                       ON cm.course_id = c.id AND cm.user_id = ? AND cm.member_role = 'teacher'
                WHERE c.owner_id = ? OR cm.user_id IS NOT NULL OR ? = 1
                ORDER BY c.title
                """, (result, row) -> new CourseRef(result.getLong("id"), result.getString("code"),
                result.getString("title")), user.getId(), user.getId(), admin ? 1 : 0);
        if (courses.isEmpty()) {
            return new Summary(0, 0, 0, 0, 0, List.of(), List.of());
        }

        String placeholders = String.join(",", courses.stream().map(ignored -> "?").toList());
        Object[] ids = courses.stream().map(CourseRef::id).toArray();

        Totals totals = jdbc.queryForObject("""
                SELECT COUNT(DISTINCT m.id) AS answers,
                       COUNT(DISTINCT CASE WHEN f.id IS NOT NULL THEN m.id END) AS rated,
                       COUNT(DISTINCT CASE WHEN f.rating = 1 THEN m.id END) AS helpful,
                       COUNT(DISTINCT CASE WHEN f.rating = -1 THEN m.id END) AS unhelpful
                FROM resources r
                JOIN resource_chunks rc ON rc.resource_id = r.id
                JOIN message_citations mc ON mc.chunk_id = rc.id
                JOIN chat_messages m ON m.id = mc.message_id AND m.role = 'assistant'
                LEFT JOIN message_feedback f ON f.message_id = m.id
                WHERE r.course_id IN (%s)
                """.formatted(placeholders), (result, row) -> new Totals(
                result.getLong("answers"), result.getLong("rated"),
                result.getLong("helpful"), result.getLong("unhelpful")), ids);

        List<CourseFeedback> perCourse = jdbc.query("""
                SELECT c.id, c.code, c.title,
                       COUNT(DISTINCT m.id) AS answers,
                       COUNT(DISTINCT CASE WHEN f.id IS NOT NULL THEN m.id END) AS rated,
                       COUNT(DISTINCT CASE WHEN f.rating = 1 THEN m.id END) AS helpful,
                       COUNT(DISTINCT CASE WHEN f.rating = -1 THEN m.id END) AS unhelpful
                FROM courses c
                JOIN resources r ON r.course_id = c.id
                JOIN resource_chunks rc ON rc.resource_id = r.id
                JOIN message_citations mc ON mc.chunk_id = rc.id
                JOIN chat_messages m ON m.id = mc.message_id AND m.role = 'assistant'
                LEFT JOIN message_feedback f ON f.message_id = m.id
                WHERE c.id IN (%s)
                GROUP BY c.id, c.code, c.title
                ORDER BY c.title
                """.formatted(placeholders), (result, row) -> new CourseFeedback(
                result.getLong("id"), result.getString("code"), result.getString("title"),
                result.getLong("answers"), result.getLong("rated"),
                result.getLong("helpful"), result.getLong("unhelpful")), ids);

        List<RecentFeedback> recent = jdbc.query("""
                SELECT m.id AS message_id, s.id AS session_id, s.title AS session_title,
                       c.code AS course_code, c.title AS course_title, m.content, f.comment, f.created_at
                FROM message_feedback f
                JOIN chat_messages m ON m.id = f.message_id AND m.role = 'assistant'
                JOIN chat_sessions s ON s.id = m.session_id
                JOIN message_citations mc ON mc.message_id = m.id
                JOIN resource_chunks rc ON rc.id = mc.chunk_id
                JOIN resources r ON r.id = rc.resource_id
                JOIN courses c ON c.id = r.course_id
                WHERE f.rating = -1 AND c.id IN (%s)
                GROUP BY m.id, s.id, s.title, c.code, c.title, m.content, f.comment, f.created_at
                ORDER BY f.created_at DESC, m.id DESC
                LIMIT 5
                """.formatted(placeholders), (result, row) -> new RecentFeedback(
                result.getLong("message_id"), result.getLong("session_id"),
                result.getString("session_title"), result.getString("course_code"),
                result.getString("course_title"), excerpt(result.getString("content")),
                result.getString("comment"), result.getTimestamp("created_at").toInstant().toString()), ids);

        Totals normalized = totals == null ? new Totals(0, 0, 0, 0) : totals;
        int helpfulRate = normalized.rated() == 0
                ? 0
                : (int) Math.round(normalized.helpful() * 100.0 / normalized.rated());
        return new Summary(normalized.answers(), normalized.rated(), normalized.helpful(),
                normalized.unhelpful(), helpfulRate, perCourse, recent);
    }

    private String excerpt(String content) {
        if (content == null) {
            return "";
        }
        String compact = content.replaceAll("\\s+", " ").strip();
        return compact.length() > 160 ? compact.substring(0, 160) + "…" : compact;
    }

    private record CourseRef(long id, String code, String title) {
    }

    private record Totals(long answers, long rated, long helpful, long unhelpful) {
    }

    public record CourseFeedback(long courseId, String code, String title, long answers, long rated,
            long helpful, long unhelpful) {
    }

    public record RecentFeedback(long messageId, long sessionId, String sessionTitle, String courseCode,
            String courseTitle, String excerpt, String comment, String createdAt) {
    }

    public record Summary(long answers, long rated, long helpful, long unhelpful, int helpfulRate,
            List<CourseFeedback> courses, List<RecentFeedback> recent) {
    }
}
