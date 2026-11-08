package org.mathhub.admin;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.time.Instant;
import java.util.List;
import org.mathhub.api.ApiExceptionHandler;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.api.PaginationMetrics;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.SecurityConfig;
import org.mathhub.auth.UserResponse;
import org.mathhub.web.TestPrincipals;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(AdminUserController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class AdminUserControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private AdminUserService adminUserService;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @MockitoBean
    private PaginationMetrics paginationMetrics;

    @BeforeEach
    void makeSessionRefreshTransparent() {
        TestPrincipals.stubSessionRefresh(jdbcUserDetailsService);
    }

    @Test
    void anonymousRequestReceivesJsonUnauthorized() throws Exception {
        mvc.perform(get("/api/v1/admin/users"))
                .andExpect(status().isUnauthorized())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_JSON))
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_REQUIRED"))
                .andExpect(jsonPath("$.traceId").isNotEmpty());
    }

    @Test
    void studentIsForbidden() throws Exception {
        mvc.perform(get("/api/v1/admin/users").with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("ACCESS_DENIED"));
    }

    private AdminUserService.AdminUserView adminView() {
        return new AdminUserService.AdminUserView(1L, "admin", "admin@example.com", "系统管理员", "active",
                List.of("admin"), Instant.parse("2026-01-02T03:04:05Z").toString());
    }

    @Test
    void adminListsAccountsWithRoles() throws Exception {
        when(adminUserService.list(PageQuery.legacy())).thenReturn(PageResponse.legacy(List.of(adminView())));

        mvc.perform(get("/api/v1/admin/users").with(user(TestPrincipals.of(1, "admin", "admin"))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].username").value("admin"))
                .andExpect(jsonPath("$[0].roles[0]").value("admin"))
                .andExpect(jsonPath("$[0].status").value("active"));
    }

    @Test
    void pagedAdminUsersReturnEnvelope() throws Exception {
        PageQuery query = new PageQuery(true, 0, 5);
        when(adminUserService.list(query)).thenReturn(PageResponse.of(List.of(adminView()), 9, query));

        mvc.perform(get("/api/v1/admin/users").param("size", "5")
                        .with(user(TestPrincipals.of(1, "admin", "admin"))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(9))
                .andExpect(jsonPath("$.page").value(0))
                .andExpect(jsonPath("$.size").value(5))
                .andExpect(jsonPath("$.items[0].username").value("admin"));
    }

    @Test
    void invalidAdminUserPageIsRejected() throws Exception {
        mvc.perform(get("/api/v1/admin/users").param("page", "-2")
                        .with(user(TestPrincipals.of(1, "admin", "admin"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.page").exists());
    }

    @Test
    void createRejectsShortPasswordBeforeCallingTheService() throws Exception {
        mvc.perform(post("/api/v1/admin/users")
                        .with(user(TestPrincipals.of(1, "admin", "admin")))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"username":"teacher01","displayName":"教师一","password":"short","roles":["teacher"]}
                                """))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.password").exists());
    }

    @Test
    void createWithoutCsrfTokenIsRejected() throws Exception {
        mvc.perform(post("/api/v1/admin/users")
                        .with(user(TestPrincipals.of(1, "admin", "admin")))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"username":"teacher01","displayName":"教师一","password":"a-long-enough-password","roles":["teacher"]}
                                """))
                .andExpect(status().isForbidden());
    }

    @Test
    void adminCreatesAccountAndReceivesCreatedUser() throws Exception {
        when(adminUserService.create(any(), any())).thenReturn(new UserResponse(9L, "teacher01", "教师一", List.of("teacher")));

        mvc.perform(post("/api/v1/admin/users")
                        .with(user(TestPrincipals.of(1, "admin", "admin")))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"username":"teacher01","displayName":"教师一","email":"teacher01@example.com","password":"a-long-enough-password","roles":["teacher"]}
                                """))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.id").value(9))
                .andExpect(jsonPath("$.roles[0]").value("teacher"));

        verify(adminUserService).create(any(), any());
    }

    @Test
    void controllerIsNotReachableWithoutAuthentication() throws Exception {
        MathHubUserPrincipal anonymous = TestPrincipals.of(0, "anonymous");
        mvc.perform(get("/api/v1/admin/users").with(user(anonymous)))
                .andExpect(status().isForbidden());
    }

    @Test
    void adminDisablesAnAccount() throws Exception {
        MathHubUserPrincipal admin = TestPrincipals.of(1, "admin", "admin");
        when(adminUserService.updateStatus(9L, "disabled", admin)).thenReturn(new AdminUserService.AdminUserView(
                9L, "teacher01", null, "教师一", "disabled", List.of("teacher"), "2026-01-02T03:04:05Z"));

        mvc.perform(patch("/api/v1/admin/users/9/status")
                        .with(user(admin))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"status":"disabled"}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("disabled"));

        verify(adminUserService).updateStatus(9L, "disabled", admin);
    }

    @Test
    void invalidStatusIsRejectedByValidation() throws Exception {
        mvc.perform(patch("/api/v1/admin/users/9/status")
                        .with(user(TestPrincipals.of(1, "admin", "admin")))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"status":"locked"}
                                """))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.status").exists());
    }

    @Test
    void adminReplacesRoles() throws Exception {
        MathHubUserPrincipal admin = TestPrincipals.of(1, "admin", "admin");
        when(adminUserService.updateRoles(eq(9L), eq(List.of("teacher", "admin")), eq(admin)))
                .thenReturn(new AdminUserService.AdminUserView(9L, "teacher01", null, "教师一", "active",
                        List.of("admin", "teacher"), "2026-01-02T03:04:05Z"));

        mvc.perform(put("/api/v1/admin/users/9/roles")
                        .with(user(admin))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"roles":["teacher","admin"]}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.roles[0]").value("admin"));
    }

    @Test
    void passwordResetRequiresTwelveCharacters() throws Exception {
        mvc.perform(post("/api/v1/admin/users/9/password")
                        .with(user(TestPrincipals.of(1, "admin", "admin")))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"password":"too-short"}
                                """))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.password").exists());
    }

    @Test
    void adminResetsPasswordWithoutEchoingIt() throws Exception {
        mvc.perform(post("/api/v1/admin/users/9/password")
                        .with(user(TestPrincipals.of(1, "admin", "admin")))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"password":"a-fresh-password-2026"}
                                """))
                .andExpect(status().isNoContent());

        verify(adminUserService).resetPassword(eq(9L), eq("a-fresh-password-2026"), any());
    }
}
