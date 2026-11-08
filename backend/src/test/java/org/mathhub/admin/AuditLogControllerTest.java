package org.mathhub.admin;

import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mathhub.api.ApiExceptionHandler;
import org.mathhub.api.PageQuery;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.SecurityConfig;
import org.mathhub.web.TestPrincipals;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(AuditLogController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class AuditLogControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private AuditLogService auditLogService;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @BeforeEach
    void makeSessionRefreshTransparent() {
        TestPrincipals.stubSessionRefresh(jdbcUserDetailsService);
    }

    @Test
    void adminReadsAuditPage() throws Exception {
        when(auditLogService.list(new PageQuery(true, 0, 20), "user.status.disabled", "user", null)).thenReturn(
                new AuditLogService.AuditPage(List.of(new AuditLogService.AuditView(
                        11L, 1L, "admin", "系统管理员", "user.status.disabled", "user", 9L,
                        "trace-1", "2026-11-07T10:00:00Z")), 1, 0, 20));

        mvc.perform(get("/api/v1/admin/audit")
                        .param("action", "user.status.disabled")
                        .param("targetType", "user")
                        .with(user(TestPrincipals.of(1, "admin", "admin"))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.items[0].action").value("user.status.disabled"))
                .andExpect(jsonPath("$.items[0].actorUsername").value("admin"));
    }

    @Test
    void invalidAuditPaginationIsRejected() throws Exception {
        mvc.perform(get("/api/v1/admin/audit").param("size", "101")
                        .with(user(TestPrincipals.of(1, "admin", "admin"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.size").exists());

        mvc.perform(get("/api/v1/admin/audit").param("page", "abc")
                        .with(user(TestPrincipals.of(1, "admin", "admin"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.page").exists());
    }

    @Test
    void nonNumericActorIdReturnsValidationError() throws Exception {
        mvc.perform(get("/api/v1/admin/audit")
                        .param("actorId", "abc")
                        .with(user(TestPrincipals.of(1, "admin", "admin"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.actorId").exists());
    }

    @Test
    void teacherCannotReadAuditLog() throws Exception {
        mvc.perform(get("/api/v1/admin/audit").with(user(TestPrincipals.of(2, "teacher01", "teacher"))))
                .andExpect(status().isForbidden());
    }
}
