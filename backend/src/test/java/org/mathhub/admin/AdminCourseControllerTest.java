package org.mathhub.admin;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.mathhub.api.ApiExceptionHandler;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.api.PaginationMetrics;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.SecurityConfig;
import org.mathhub.web.TestPrincipals;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(AdminCourseController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class AdminCourseControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private AdminCourseService adminCourseService;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @MockitoBean
    private PaginationMetrics paginationMetrics;

    private static AdminCourseService.AdminCourseView course(long ownerId) {
        return new AdminCourseService.AdminCourseView(4L, "MATH101", "数学建模方法与实践",
                ownerId, "audit-teacher", "王老师", "published", 3L, "2026-01-02T03:04:05Z");
    }

    @BeforeEach
    void makeSessionRefreshTransparent() {
        TestPrincipals.stubSessionRefresh(jdbcUserDetailsService);
    }

    @Test
    void anonymousCannotListCourses() throws Exception {
        mvc.perform(get("/api/v1/admin/courses"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void teacherCannotListCourses() throws Exception {
        mvc.perform(get("/api/v1/admin/courses")
                        .with(user(TestPrincipals.of(9, "audit-teacher", "teacher"))))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("ACCESS_DENIED"));
    }

    @Test
    void legacyListStaysAnArray() throws Exception {
        when(adminCourseService.list(PageQuery.legacy(), null, null))
                .thenReturn(PageResponse.legacy(List.of(course(2L))));

        mvc.perform(get("/api/v1/admin/courses")
                        .with(user(TestPrincipals.of(1, "audit-admin", "admin"))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].code").value("MATH101"))
                .andExpect(jsonPath("$[0].memberCount").value(3));
    }

    @Test
    void pagedListReturnsEnvelope() throws Exception {
        PageQuery query = new PageQuery(true, 0, 5);
        when(adminCourseService.list(query, "数学", "published"))
                .thenReturn(PageResponse.of(List.of(course(2L)), 7, query));

        mvc.perform(get("/api/v1/admin/courses")
                        .param("page", "0")
                        .param("size", "5")
                        .param("q", "数学")
                        .param("status", "published")
                        .with(user(TestPrincipals.of(1, "audit-admin", "admin"))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(7))
                .andExpect(jsonPath("$.size").value(5))
                .andExpect(jsonPath("$.items[0].ownerDisplayName").value("王老师"));
    }

    @Test
    void invalidPageIsRejected() throws Exception {
        mvc.perform(get("/api/v1/admin/courses")
                        .param("size", "101")
                        .with(user(TestPrincipals.of(1, "audit-admin", "admin"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.size").exists());
    }

    @Test
    void ownerChangeReturnsTheUpdatedCourse() throws Exception {
        MathHubUserPrincipal admin = TestPrincipals.of(1, "audit-admin", "admin");
        when(adminCourseService.changeOwner(eq(4L), eq(8L), eq(1L))).thenReturn(course(8L));

        mvc.perform(patch("/api/v1/admin/courses/4/owner")
                        .with(user(admin))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"userId\":8}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.ownerId").value(8));
    }

    @Test
    void ownerChangeValidatesTheUser() throws Exception {
        MathHubUserPrincipal admin = TestPrincipals.of(1, "audit-admin", "admin");

        mvc.perform(patch("/api/v1/admin/courses/4/owner")
                        .with(user(admin))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"userId\":null}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.userId").exists());
    }

    @Test
    void ownerChangeRequiresCsrf() throws Exception {
        MathHubUserPrincipal admin = TestPrincipals.of(1, "audit-admin", "admin");

        mvc.perform(patch("/api/v1/admin/courses/4/owner")
                        .with(user(admin))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"userId\":8}"))
                .andExpect(status().isForbidden());
    }
}
