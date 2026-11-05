package org.mathhub.courses;

import jakarta.validation.Valid;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.security.core.Authentication;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.web.bind.annotation.PostMapping;

@RestController
@RequestMapping("/api/v1/courses")
public class CourseController {
    private final CourseService courseService;

    public CourseController(CourseService courseService) {
        this.courseService = courseService;
    }

    @GetMapping
    public java.util.List<CourseService.CourseView> listCourses(Authentication authentication) {
        return courseService.listCourses((MathHubUserPrincipal) authentication.getPrincipal());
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
}
