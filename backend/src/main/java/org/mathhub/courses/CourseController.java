package org.mathhub.courses;

import jakarta.validation.Valid;
import java.util.List;
import java.util.Map;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.api.PaginationMetrics;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.web.bind.annotation.RequestParam;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/courses")
public class CourseController {
    private static final Logger LOG = LoggerFactory.getLogger(CourseController.class);
    private final CourseService courseService;
    private final CourseMemberService courseMemberService;
    private final PaginationMetrics paginationMetrics;

    public CourseController(CourseService courseService, CourseMemberService courseMemberService,
                            PaginationMetrics paginationMetrics) {
        this.courseService = courseService;
        this.courseMemberService = courseMemberService;
        this.paginationMetrics = paginationMetrics;
    }

    @GetMapping
    public Object listCourses(
            @RequestParam(required = false) String page,
            @RequestParam(required = false) String size,
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String status,
            Authentication authentication) {
        PageQuery query = PageQuery.parse(page, size);
        if (!query.paged()) {
            paginationMetrics.recordLegacy("GET /api/v1/courses");
            LOG.debug("legacy pagination call endpoint=GET /api/v1/courses");
        }
        PageResponse<CourseService.CourseView> response = courseService.listCourses(
                (MathHubUserPrincipal) authentication.getPrincipal(), query, q, status);
        return response.unwrap(query);
    }

    @PostMapping
    @PreAuthorize("hasAuthority('ROLE_TEACHER') or hasAuthority('ROLE_ADMIN')")
    public CourseService.CourseView createCourse(@Valid @RequestBody CourseService.CourseCreateRequest request, Authentication authentication) {
        return courseService.createCourse(request, (MathHubUserPrincipal) authentication.getPrincipal());
    }

    @GetMapping("/{courseId}")
    @PreAuthorize("@courseAuthorization.canReadCourse(authentication, #p0)")
    public CourseService.CourseView getCourse(@PathVariable long courseId) {
        return courseService.getCourse(courseId);
    }

    @PutMapping("/{courseId}")
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication, #p0)")
    public CourseService.CourseView updateCourse(
            @PathVariable long courseId,
            @Valid @RequestBody CourseService.CourseUpdateRequest request) {
        return courseService.updateCourse(courseId, request);
    }

    @GetMapping("/{courseId}/members")
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication, #p0)")
    public List<CourseMemberService.CourseMemberView> listMembers(@PathVariable long courseId) {
        return courseMemberService.listMembers(courseId);
    }

    @PostMapping("/{courseId}/members")
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication, #p0)")
    public CourseMemberService.CourseMemberView addMember(
            @PathVariable long courseId,
            @Valid @RequestBody CourseMemberService.AddMemberRequest request,
            Authentication authentication) {
        return courseMemberService.addMember(courseId, request.userId(), request.memberRole(),
                (MathHubUserPrincipal) authentication.getPrincipal());
    }

    @DeleteMapping("/{courseId}/members/{userId}")
    @PreAuthorize("@courseAuthorization.canManageCourse(authentication, #p0)")
    public Map<String, String> removeMember(
            @PathVariable long courseId,
            @PathVariable long userId,
            Authentication authentication) {
        courseMemberService.removeMember(courseId, userId, (MathHubUserPrincipal) authentication.getPrincipal());
        return Map.of("status", "removed");
    }
}
