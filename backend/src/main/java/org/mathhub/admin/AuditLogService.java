package org.mathhub.admin;

import java.util.ArrayList;
import java.util.List;
import org.mathhub.api.PageQuery;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

@Service
public class AuditLogService {
    private final JdbcTemplate jdbc;

    public AuditLogService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public AuditPage list(PageQuery query, String action, String targetType, Long actorId) {
        int safePage = query.page();
        int safeSize = query.size();
        StringBuilder where = new StringBuilder(" WHERE 1 = 1");
        List<Object> arguments = new ArrayList<>();
        if (action != null && !action.isBlank()) {
            where.append(" AND a.action = ?");
            arguments.add(action.strip());
        }
        if (targetType != null && !targetType.isBlank()) {
            where.append(" AND a.target_type = ?");
            arguments.add(targetType.strip());
        }
        if (actorId != null) {
            where.append(" AND a.actor_id = ?");
            arguments.add(actorId);
        }

        Long total = jdbc.queryForObject("SELECT COUNT(*) FROM audit_logs a" + where, Long.class, arguments.toArray());
        List<Object> pageArguments = new ArrayList<>(arguments);
        pageArguments.add(safeSize);
        pageArguments.add((long) safePage * safeSize);
        List<AuditView> items = jdbc.query("""
                SELECT a.id, a.actor_id, u.username, u.display_name, a.action, a.target_type, a.target_id,
                       a.trace_id, a.created_at
                FROM audit_logs a
                LEFT JOIN users u ON u.id = a.actor_id
                """ + where + " ORDER BY a.created_at DESC, a.id DESC LIMIT ? OFFSET ?",
                (result, row) -> new AuditView(
                        result.getLong("id"),
                        result.getObject("actor_id", Long.class),
                        result.getString("username"),
                        result.getString("display_name"),
                        result.getString("action"),
                        result.getString("target_type"),
                        result.getObject("target_id", Long.class),
                        result.getString("trace_id"),
                        result.getTimestamp("created_at").toInstant().toString()),
                pageArguments.toArray());
        return new AuditPage(items, total == null ? 0 : total, safePage, safeSize);
    }

    public record AuditView(long id, Long actorId, String actorUsername, String actorDisplayName,
            String action, String targetType, Long targetId, String traceId, String createdAt) {
    }

    public record AuditPage(List<AuditView> items, long total, int page, int size) {
    }
}
