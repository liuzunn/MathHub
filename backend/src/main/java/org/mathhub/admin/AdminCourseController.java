package org.mathhub.admin;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Positive;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.api.PaginationMetrics;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/admin/courses")
public class AdminCourseController {
    private final AdminCourseService adminCourseService;
    private final PaginationMetrics paginationMetrics;

    public AdminCourseController(AdminCourseService adminCourseService, PaginationMetrics paginationMetrics) {
        this.adminCourseService = adminCourseService;
        this.paginationMetrics = paginationMetrics;
    }

    @GetMapping
    @PreAuthorize("hasAuthority('ROLE_ADMIN')")
    public Object list(
            @RequestParam(required = false) String page,
            @RequestParam(required = false) String size,
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String status) {
        PageQuery query = PageQuery.parse(page, size);
        if (!query.paged()) {
            paginationMetrics.recordLegacy("GET /api/v1/admin/courses");
        }
        PageResponse<AdminCourseService.AdminCourseView> response = adminCourseService.list(query, q, status);
        return response.unwrap(query);
    }

    @GetMapping("/{courseId}")
    @PreAuthorize("hasAuthority('ROLE_ADMIN')")
    public AdminCourseService.AdminCourseView get(@PathVariable long courseId) {
        return adminCourseService.find(courseId);
    }

    @PatchMapping("/{courseId}/owner")
    @PreAuthorize("hasAuthority('ROLE_ADMIN')")
    public AdminCourseService.AdminCourseView changeOwner(
            @PathVariable long courseId,
            @Valid @RequestBody ChangeOwnerRequest request,
            Authentication authentication) {
        return adminCourseService.changeOwner(courseId, request.userId(),
                ((MathHubUserPrincipal) authentication.getPrincipal()).getId());
    }

    public record ChangeOwnerRequest(
            @NotNull @Positive Long userId) {}
}
