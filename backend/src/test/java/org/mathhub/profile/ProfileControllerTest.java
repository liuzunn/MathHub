package org.mathhub.profile;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.mathhub.api.ApiExceptionHandler;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.LoginRateLimiter;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.SecurityConfig;
import org.mathhub.web.TestPrincipals;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.server.ResponseStatusException;

@WebMvcTest(ProfileController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class ProfileControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private ProfileService profileService;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @MockitoBean
    private LoginRateLimiter loginRateLimiter;

    private static ProfileView view() {
        return new ProfileView(7L, "student01", "刘同学", "student01@example.com",
                List.of("student"), "2026-01-02T03:04:05Z");
    }

    @BeforeEach
    void makeSessionRefreshTransparent() {
        TestPrincipals.stubSessionRefresh(jdbcUserDetailsService);
    }

    @Test
    void profileRequiresAuthentication() throws Exception {
        mvc.perform(get("/api/v1/me/profile"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_REQUIRED"));
    }

    @Test
    void profileIsScopedToTheSignedInAccount() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(profileService.find(7L)).thenReturn(view());

        mvc.perform(get("/api/v1/me/profile").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.username").value("student01"))
                .andExpect(jsonPath("$.email").value("student01@example.com"))
                .andExpect(jsonPath("$.roles[0]").value("student"));
    }

    @Test
    void blankDisplayNameFailsValidation() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");

        mvc.perform(patch("/api/v1/me/profile")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"displayName\":\"  \",\"email\":\"student01@example.com\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.displayName").exists());

        verify(profileService, never()).update(anyLong(), any(), any(), anyLong());
    }

    @Test
    void duplicateEmailBecomesConflict() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(profileService.update(eq(7L), eq("刘同学"), eq("taken@example.com"), eq(7L)))
                .thenThrow(new ResponseStatusException(HttpStatus.CONFLICT, "该邮箱已被其他账号使用。"));

        mvc.perform(patch("/api/v1/me/profile")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"displayName\":\"刘同学\",\"email\":\"taken@example.com\"}"))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.message").value("该邮箱已被其他账号使用。"));
    }

    @Test
    void profileUpdateRequiresCsrf() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");

        mvc.perform(patch("/api/v1/me/profile")
                        .with(user(student))
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"displayName\":\"刘同学\"}"))
                .andExpect(status().isForbidden());

        verify(profileService, never()).update(anyLong(), any(), any(), anyLong());
    }

    @Test
    void successfulUpdateReturnsTheFreshProfile() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(profileService.update(eq(7L), eq("刘同学"), eq("student01@example.com"), eq(7L))).thenReturn(view());

        mvc.perform(patch("/api/v1/me/profile")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"displayName\":\"刘同学\",\"email\":\"student01@example.com\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.displayName").value("刘同学"));
    }

    @Test
    void wrongCurrentPasswordIsRejectedAndCounted() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        doThrowBadRequest();

        mvc.perform(post("/api/v1/me/password")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"wrong-password\",\"newPassword\":\"BrandNewPass2026!\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("当前密码不正确。"));

        verify(loginRateLimiter).recordFailure(anyString());
        verify(loginRateLimiter, never()).reset(anyString());
    }

    @Test
    void changingPasswordSkipsWhenThrottled() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(loginRateLimiter.retryAfterSeconds(anyString())).thenReturn(299L);

        mvc.perform(post("/api/v1/me/password")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"CorrectPass2026!\",\"newPassword\":\"BrandNewPass2026!\"}"))
                .andExpect(status().isTooManyRequests())
                .andExpect(header().string("Retry-After", "299"))
                .andExpect(jsonPath("$.code").value("TOO_MANY_REQUESTS"));

        verify(profileService, never()).changePassword(anyLong(), anyString(), anyString(), anyLong());
    }

    @Test
    void successfulPasswordChangeReturnsNoContent() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");

        mvc.perform(post("/api/v1/me/password")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"CorrectPass2026!\",\"newPassword\":\"BrandNewPass2026!\"}"))
                .andExpect(status().isNoContent());

        verify(profileService).changePassword(7L, "CorrectPass2026!", "BrandNewPass2026!", 7L);
        verify(loginRateLimiter).reset(anyString());
    }

    @Test
    void shortNewPasswordFailsValidation() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");

        mvc.perform(post("/api/v1/me/password")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"currentPassword\":\"CorrectPass2026!\",\"newPassword\":\"short\"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.newPassword").exists());

        verify(profileService, never()).changePassword(anyLong(), anyString(), anyString(), anyLong());
    }

    private void doThrowBadRequest() {
        org.mockito.Mockito.doThrow(new ResponseStatusException(HttpStatus.BAD_REQUEST, "当前密码不正确。"))
                .when(profileService).changePassword(anyLong(), anyString(), anyString(), anyLong());
    }
}
