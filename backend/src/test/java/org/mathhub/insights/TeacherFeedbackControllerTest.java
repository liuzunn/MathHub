package org.mathhub.insights;

import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mathhub.api.ApiExceptionHandler;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.SecurityConfig;
import org.mathhub.web.TestPrincipals;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(TeacherFeedbackController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class TeacherFeedbackControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private TeacherFeedbackService teacherFeedbackService;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @BeforeEach
    void makeSessionRefreshTransparent() {
        TestPrincipals.stubSessionRefresh(jdbcUserDetailsService);
    }

    @Test
    void teacherReadsFeedbackSummaryForOwnCourses() throws Exception {
        MathHubUserPrincipal teacher = TestPrincipals.of(2, "teacher01", "teacher");
        when(teacherFeedbackService.summary(teacher)).thenReturn(new TeacherFeedbackService.Summary(
                12, 8, 6, 2, 75,
                List.of(new TeacherFeedbackService.CourseFeedback(3L, "MATH101", "数学建模", 12, 8, 6, 2)),
                List.of(new TeacherFeedbackService.RecentFeedback(31L, 5L, "线性规划答疑", "MATH101",
                        "数学建模", "标准形式要求……", "引用页码对不上", "2026-11-07T09:00:00Z"))));

        mvc.perform(get("/api/v1/teacher/feedback").with(user(teacher)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.answers").value(12))
                .andExpect(jsonPath("$.helpfulRate").value(75))
                .andExpect(jsonPath("$.courses[0].code").value("MATH101"))
                .andExpect(jsonPath("$.recent[0].comment").value("引用页码对不上"));
    }

    @Test
    void studentCannotReadTeacherFeedback() throws Exception {
        mvc.perform(get("/api/v1/teacher/feedback")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isForbidden());
    }
}
