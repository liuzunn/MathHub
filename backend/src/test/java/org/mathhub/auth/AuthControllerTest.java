package org.mathhub.auth;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.mathhub.api.ApiExceptionHandler;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(AuthController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class, LoginRateLimiter.class})
class AuthControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private AuthenticationManager authenticationManager;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    private org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder login(String username) {
        return post("/api/v1/auth/login")
                .with(csrf())
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                        {"username":"%s","password":"wrong-password"}
                        """.formatted(username));
    }

    @Test
    void repeatedFailuresAreThrottledWithRetryAfter() throws Exception {
        when(authenticationManager.authenticate(any())).thenThrow(new BadCredentialsException("bad credentials"));

        for (int attempt = 0; attempt < 5; attempt++) {
            mvc.perform(login("teacher01"))
                    .andExpect(status().isUnauthorized())
                    .andExpect(jsonPath("$.code").value("REQUEST_FAILED"));
        }

        mvc.perform(login("teacher01"))
                .andExpect(status().isTooManyRequests())
                .andExpect(header().exists("Retry-After"))
                .andExpect(jsonPath("$.code").value("TOO_MANY_REQUESTS"))
                .andExpect(jsonPath("$.details.retryAfterSeconds").isNumber());

        // The throttle answers before any password verification happens.
        verify(authenticationManager, times(5)).authenticate(any());
    }

    @Test
    void differentUsernamesKeepIndependentBudgets() throws Exception {
        when(authenticationManager.authenticate(any())).thenThrow(new BadCredentialsException("bad credentials"));

        for (int attempt = 0; attempt < 5; attempt++) {
            mvc.perform(login("student01")).andExpect(status().isUnauthorized());
        }
        mvc.perform(login("student01")).andExpect(status().isTooManyRequests());
        mvc.perform(login("student02")).andExpect(status().isUnauthorized());
    }
}
