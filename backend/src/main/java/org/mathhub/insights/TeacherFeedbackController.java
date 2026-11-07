package org.mathhub.insights;

import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/teacher/feedback")
public class TeacherFeedbackController {
    private final TeacherFeedbackService teacherFeedbackService;

    public TeacherFeedbackController(TeacherFeedbackService teacherFeedbackService) {
        this.teacherFeedbackService = teacherFeedbackService;
    }

    @GetMapping
    @PreAuthorize("hasAnyAuthority('ROLE_TEACHER', 'ROLE_ADMIN')")
    public TeacherFeedbackService.Summary summary(Authentication authentication) {
        return teacherFeedbackService.summary((MathHubUserPrincipal) authentication.getPrincipal());
    }
}
