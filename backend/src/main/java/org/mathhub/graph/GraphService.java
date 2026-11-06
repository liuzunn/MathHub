package org.mathhub.graph;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.mathhub.courses.CourseAuthorizationService;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.Authentication;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;

@Service
public class GraphService {
    public static final Set<String> NODE_TYPES = Set.of("concept", "algorithm", "tool", "competition", "course", "resource");
    public static final Set<String> RELATION_TYPES = Set.of("prerequisite", "uses", "applies_to", "teaches", "references");
    private static final Set<String> NODE_STATUSES = Set.of("published", "draft");

    private final JdbcTemplate jdbcTemplate;
    private final CourseAuthorizationService courseAuthorization;

    public GraphService(JdbcTemplate jdbcTemplate, CourseAuthorizationService courseAuthorization) {
        this.jdbcTemplate = jdbcTemplate;
        this.courseAuthorization = courseAuthorization;
    }

    public GraphView graph(long courseId, String keyword, Authentication authentication) {
        boolean manager = courseAuthorization.canManageCourse(authentication, courseId);
        String like = keyword == null || keyword.isBlank() ? null : "%" + keyword.strip() + "%";
        List<NodeRow> rows = jdbcTemplate.query("""
                SELECT n.id, n.node_type, n.name, n.description, n.course_id, n.created_by, n.status
                FROM knowledge_nodes n
                WHERE (n.course_id = ? OR n.course_id IS NULL)
                  AND (? = TRUE OR n.status = 'published')
                  AND (? = FALSE OR n.name LIKE ? OR n.description LIKE ?)
                ORDER BY n.name
                """, (result, row) -> new NodeRow(result.getLong("id"), result.getString("node_type"),
                result.getString("name"), result.getString("description"),
                (Long) result.getObject("course_id", Long.class), result.getString("status"),
                result.getLong("created_by")), courseId, manager, like != null, like, like);

        Map<Long, List<NodeResourceView>> links = new HashMap<>();
        jdbcTemplate.query("""
                SELECT l.node_id, r.id, r.title, r.status
                FROM node_resource_links l
                JOIN resources r ON r.id = l.resource_id
                JOIN knowledge_nodes n ON n.id = l.node_id
                WHERE (n.course_id = ? OR n.course_id IS NULL)
                  AND (? = TRUE OR r.status = 'published')
                ORDER BY r.title
                """, result -> {
            links.computeIfAbsent(result.getLong("node_id"), key -> new ArrayList<>())
                    .add(new NodeResourceView(result.getLong("id"), result.getString("title"), result.getString("status")));
        }, courseId, manager);

        List<NodeView> nodes = new ArrayList<>(rows.size());
        for (NodeRow row : rows) {
            nodes.add(new NodeView(row.id(), row.nodeType(), row.name(), row.description(), row.courseId(),
                    row.status(), row.createdBy(), List.copyOf(links.getOrDefault(row.id(), List.of()))));
        }

        List<EdgeView> edges = jdbcTemplate.query("""
                SELECT e.id, e.source_node_id, e.target_node_id, e.relation_type
                FROM knowledge_edges e
                JOIN knowledge_nodes s ON s.id = e.source_node_id
                JOIN knowledge_nodes t ON t.id = e.target_node_id
                WHERE (s.course_id = ? OR s.course_id IS NULL)
                  AND (t.course_id = ? OR t.course_id IS NULL)
                  AND (? = TRUE OR (s.status = 'published' AND t.status = 'published'))
                ORDER BY e.id
                """, (result, row) -> new EdgeView(result.getLong("id"), result.getLong("source_node_id"),
                result.getLong("target_node_id"), result.getString("relation_type")), courseId, courseId, manager);

        return new GraphView(courseId, nodes, edges);
    }

    @Transactional
    public NodeView createNode(Long courseId, String nodeType, String name, String description, long actorId) {
        String type = normalizeNodeType(nodeType);
        String nodeName = requireName(name);
        String nodeDescription = normalizeDescription(description);
        jdbcTemplate.update("""
                INSERT INTO knowledge_nodes(node_type, name, description, course_id, created_by, status)
                VALUES(?, ?, ?, ?, ?, 'published')
                """, type, nodeName, nodeDescription, courseId, actorId);
        long id = requireLastInsertId();
        audit(actorId, "graph.node.created", "knowledge_node", id);
        return node(id);
    }

    @Transactional
    public NodeView updateNode(long id, String name, String description, String status, long actorId) {
        requireNode(id);
        String nodeName = requireName(name);
        String nodeDescription = normalizeDescription(description);
        String nodeStatus = normalizeStatus(status);
        jdbcTemplate.update("UPDATE knowledge_nodes SET name = ?, description = ?, status = ? WHERE id = ?",
                nodeName, nodeDescription, nodeStatus, id);
        audit(actorId, "graph.node.updated", "knowledge_node", id);
        return node(id);
    }

    @Transactional
    public void deleteNode(long id, long actorId) {
        requireNode(id);
        jdbcTemplate.update("DELETE FROM node_resource_links WHERE node_id = ?", id);
        jdbcTemplate.update("DELETE FROM knowledge_edges WHERE source_node_id = ? OR target_node_id = ?", id, id);
        jdbcTemplate.update("DELETE FROM knowledge_nodes WHERE id = ?", id);
        audit(actorId, "graph.node.deleted", "knowledge_node", id);
    }

    @Transactional
    public NodeView linkResource(long nodeId, long resourceId, long actorId) {
        Long nodeCourseId = nodeCourse(nodeId);
        Long resourceCourseId = resourceCourse(resourceId);
        if (nodeCourseId != null && resourceCourseId != null && !nodeCourseId.equals(resourceCourseId)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "只能关联同一门课程下的资源。");
        }
        try {
            jdbcTemplate.update("INSERT INTO node_resource_links(node_id, resource_id) VALUES(?, ?)", nodeId, resourceId);
        } catch (DuplicateKeyException duplicate) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该资源已关联到此节点。");
        }
        audit(actorId, "graph.node.resource_linked", "knowledge_node", nodeId);
        return node(nodeId);
    }

    @Transactional
    public void unlinkResource(long nodeId, long resourceId, long actorId) {
        requireNode(nodeId);
        int removed = jdbcTemplate.update("DELETE FROM node_resource_links WHERE node_id = ? AND resource_id = ?", nodeId, resourceId);
        if (removed == 0) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "该节点未关联此资源。");
        }
        audit(actorId, "graph.node.resource_unlinked", "knowledge_node", nodeId);
    }

    @Transactional
    public EdgeView createEdge(long sourceNodeId, long targetNodeId, String relationType, long actorId) {
        String relation = normalizeRelationType(relationType);
        if (sourceNodeId == targetNodeId) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "关系的起点和终点不能是同一个节点。");
        }
        Long sourceCourseId = nodeCourse(sourceNodeId);
        Long targetCourseId = nodeCourse(targetNodeId);
        if (sourceCourseId != null && targetCourseId != null && !sourceCourseId.equals(targetCourseId)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "不同课程的知识节点之间不能建立关系。");
        }
        try {
            jdbcTemplate.update("INSERT INTO knowledge_edges(source_node_id, target_node_id, relation_type, created_by) VALUES(?, ?, ?, ?)",
                    sourceNodeId, targetNodeId, relation, actorId);
        } catch (DuplicateKeyException duplicate) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该关系已存在。");
        }
        long id = requireLastInsertId();
        audit(actorId, "graph.edge.created", "knowledge_edge", id);
        return new EdgeView(id, sourceNodeId, targetNodeId, relation);
    }

    @Transactional
    public void deleteEdge(long id, long actorId) {
        int removed = jdbcTemplate.update("DELETE FROM knowledge_edges WHERE id = ?", id);
        if (removed == 0) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "知识关系不存在。");
        }
        audit(actorId, "graph.edge.deleted", "knowledge_edge", id);
    }

    public NodeView node(long id) {
        List<NodeRow> rows = jdbcTemplate.query("""
                SELECT id, node_type, name, description, course_id, created_by, status
                FROM knowledge_nodes WHERE id = ?
                """, (result, row) -> new NodeRow(result.getLong("id"), result.getString("node_type"),
                result.getString("name"), result.getString("description"),
                (Long) result.getObject("course_id", Long.class), result.getString("status"),
                result.getLong("created_by")), id);
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "知识节点不存在。");
        }
        NodeRow row = rows.get(0);
        List<NodeResourceView> resources = jdbcTemplate.query("""
                SELECT r.id, r.title, r.status
                FROM node_resource_links l JOIN resources r ON r.id = l.resource_id
                WHERE l.node_id = ?
                ORDER BY r.title
                """, (result, resourceRow) -> new NodeResourceView(result.getLong("id"), result.getString("title"),
                result.getString("status")), id);
        return new NodeView(row.id(), row.nodeType(), row.name(), row.description(), row.courseId(),
                row.status(), row.createdBy(), resources);
    }

    private String normalizeNodeType(String raw) {
        String type = raw == null ? "" : raw.strip().toLowerCase(Locale.ROOT);
        if (!NODE_TYPES.contains(type)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "知识节点类型无效。");
        }
        return type;
    }

    private String normalizeRelationType(String raw) {
        String relation = raw == null ? "" : raw.strip().toLowerCase(Locale.ROOT);
        if (!RELATION_TYPES.contains(relation)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "知识关系类型无效。");
        }
        return relation;
    }

    private String normalizeStatus(String raw) {
        String status = raw == null ? "" : raw.strip().toLowerCase(Locale.ROOT);
        if (!NODE_STATUSES.contains(status)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "知识节点状态无效。");
        }
        return status;
    }

    private String requireName(String name) {
        if (name == null || name.isBlank() || name.strip().length() > 200) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "节点名称必填且不能超过 200 个字符。");
        }
        return name.strip();
    }

    private String normalizeDescription(String description) {
        if (description != null && description.length() > 10000) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "节点描述不能超过 10000 个字符。");
        }
        return description;
    }

    private Long nodeCourse(long nodeId) {
        List<Long> rows = jdbcTemplate.query("SELECT course_id FROM knowledge_nodes WHERE id = ?",
                (result, row) -> (Long) result.getObject("course_id", Long.class), nodeId);
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "知识节点不存在。");
        }
        return rows.get(0);
    }

    private Long resourceCourse(long resourceId) {
        List<Long> rows = jdbcTemplate.query("SELECT course_id FROM resources WHERE id = ?",
                (result, row) -> (Long) result.getObject("course_id", Long.class), resourceId);
        if (rows.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "资源不存在。");
        }
        return rows.get(0);
    }

    private void requireNode(long nodeId) {
        nodeCourse(nodeId);
    }

    private long requireLastInsertId() {
        Long id = jdbcTemplate.queryForObject("SELECT LAST_INSERT_ID()", Long.class);
        if (id == null) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "无法读取新建节点编号。");
        }
        return id;
    }

    private void audit(long actorId, String action, String targetType, long targetId) {
        jdbcTemplate.update("INSERT INTO audit_logs(actor_id, action, target_type, target_id) VALUES(?, ?, ?, ?)",
                actorId, action, targetType, targetId);
    }

    public record NodeResourceView(long id, String title, String status) {
    }

    public record NodeView(long id, String nodeType, String name, String description, Long courseId, String status,
            long createdBy, List<NodeResourceView> resources) {
    }

    public record EdgeView(long id, long sourceNodeId, long targetNodeId, String relationType) {
    }

    public record GraphView(long courseId, List<NodeView> nodes, List<EdgeView> edges) {
    }

    private record NodeRow(long id, String nodeType, String name, String description, Long courseId, String status,
            long createdBy) {
    }
}
