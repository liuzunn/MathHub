package org.mathhub.graph;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
public class GraphController {
    private final GraphService service;
    private final GraphAuthorizationService authorization;

    public GraphController(GraphService service, GraphAuthorizationService authorization) {
        this.service = service;
        this.authorization = authorization;
    }

    @GetMapping("/graph")
    public GraphService.GraphView graph(@RequestParam long courseId, @RequestParam(required = false) String keyword,
            Authentication authentication) {
        requireRead(authentication, courseId);
        return service.graph(courseId, keyword, authentication);
    }

    @PostMapping("/knowledge-nodes")
    public GraphService.NodeView createNode(@Valid @RequestBody NodeRequest request, Authentication authentication) {
        if (!authorization.canManageCourseOrGlobal(authentication, request.courseId())) {
            throw new AccessDeniedException("当前账号无权在该课程下创建知识节点。");
        }
        return service.createNode(request.courseId(), request.nodeType(), request.name(), request.description(), user(authentication).getId());
    }

    @PutMapping("/knowledge-nodes/{nodeId}")
    public GraphService.NodeView updateNode(@PathVariable long nodeId, @Valid @RequestBody NodeUpdateRequest request,
            Authentication authentication) {
        requireManageNode(authentication, nodeId);
        return service.updateNode(nodeId, request.name(), request.description(), request.status(), user(authentication).getId());
    }

    @DeleteMapping("/knowledge-nodes/{nodeId}")
    public void deleteNode(@PathVariable long nodeId, Authentication authentication) {
        requireManageNode(authentication, nodeId);
        service.deleteNode(nodeId, user(authentication).getId());
    }

    @PostMapping("/knowledge-nodes/{nodeId}/resources")
    public GraphService.NodeView linkResource(@PathVariable long nodeId, @Valid @RequestBody LinkRequest request,
            Authentication authentication) {
        if (!authorization.canLinkResource(authentication, nodeId, request.resourceId())) {
            throw new AccessDeniedException("当前账号无权把该资源关联到此知识节点。");
        }
        return service.linkResource(nodeId, request.resourceId(), user(authentication).getId());
    }

    @DeleteMapping("/knowledge-nodes/{nodeId}/resources/{resourceId}")
    public void unlinkResource(@PathVariable long nodeId, @PathVariable long resourceId, Authentication authentication) {
        requireManageNode(authentication, nodeId);
        service.unlinkResource(nodeId, resourceId, user(authentication).getId());
    }

    @PostMapping("/knowledge-edges")
    public GraphService.EdgeView createEdge(@Valid @RequestBody EdgeRequest request, Authentication authentication) {
        if (!authorization.canManageEdgeRequest(authentication, request.sourceNodeId(), request.targetNodeId())) {
            throw new AccessDeniedException("当前账号无权维护这两个知识节点之间的关系。");
        }
        return service.createEdge(request.sourceNodeId(), request.targetNodeId(), request.relationType(), user(authentication).getId());
    }

    @DeleteMapping("/knowledge-edges/{edgeId}")
    public void deleteEdge(@PathVariable long edgeId, Authentication authentication) {
        if (!authorization.canManageEdge(authentication, edgeId)) {
            throw new AccessDeniedException("当前账号无权删除该知识关系。");
        }
        service.deleteEdge(edgeId, user(authentication).getId());
    }

    private void requireRead(Authentication authentication, long courseId) {
        if (!authorization.canReadGraph(authentication, courseId)) {
            throw new AccessDeniedException("当前账号无权访问此课程的知识图谱。");
        }
    }

    private void requireManageNode(Authentication authentication, long nodeId) {
        if (!authorization.canManageNode(authentication, nodeId)) {
            throw new AccessDeniedException("当前账号无权维护该知识节点。");
        }
    }

    private MathHubUserPrincipal user(Authentication authentication) {
        return (MathHubUserPrincipal) authentication.getPrincipal();
    }

    public record NodeRequest(
            @NotBlank @Size(max = 32) String nodeType,
            @NotBlank @Size(max = 200) String name,
            @Size(max = 10000) String description,
            Long courseId) {
    }

    public record NodeUpdateRequest(
            @NotBlank @Size(max = 200) String name,
            @Size(max = 10000) String description,
            @NotBlank @Size(max = 20) String status) {
    }

    public record LinkRequest(long resourceId) {
    }

    public record EdgeRequest(
            long sourceNodeId,
            long targetNodeId,
            @NotBlank @Size(max = 40) String relationType) {
    }
}
