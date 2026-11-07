package org.mathhub.auth;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.servlet.http.HttpSession;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.time.Duration;
import java.util.Locale;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.security.authentication.AuthenticationManager;
import org.springframework.security.core.AuthenticationException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContext;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.context.SecurityContextRepository;
import org.springframework.security.web.csrf.CookieCsrfTokenRepository;
import org.springframework.security.web.csrf.CsrfToken;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
public class AuthController {
    private final AuthenticationManager authenticationManager;
    private final SecurityContextRepository securityContextRepository;
    private final CookieCsrfTokenRepository csrfTokenRepository;
    private final Duration sessionTimeout;
    private final LoginRateLimiter loginRateLimiter;
    private final boolean trustForwardedFor;

    public AuthController(
            AuthenticationManager authenticationManager,
            SecurityContextRepository securityContextRepository,
            CookieCsrfTokenRepository csrfTokenRepository,
            LoginRateLimiter loginRateLimiter,
            @Value("${server.servlet.session.timeout:8h}") Duration sessionTimeout,
            @Value("${mathhub.auth.trust-forwarded-for:false}") boolean trustForwardedFor) {
        this.authenticationManager = authenticationManager;
        this.securityContextRepository = securityContextRepository;
        this.csrfTokenRepository = csrfTokenRepository;
        this.loginRateLimiter = loginRateLimiter;
        this.sessionTimeout = sessionTimeout;
        this.trustForwardedFor = trustForwardedFor;
    }

    @GetMapping("/auth/csrf")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void csrf(CsrfToken csrfToken) {
        csrfToken.getToken();
    }

    @PostMapping("/auth/login")
    public UserResponse login(
            @Valid @RequestBody LoginRequest loginRequest,
            HttpServletRequest request,
            HttpServletResponse response) {
        Authentication authentication;
        String attemptKey = attemptKey(loginRequest.username(), request);
        long retryAfter = loginRateLimiter.retryAfterSeconds(attemptKey);
        if (retryAfter > 0) {
            throw new LoginRateLimitedException(retryAfter);
        }
        try {
            authentication = authenticationManager.authenticate(
                    UsernamePasswordAuthenticationToken.unauthenticated(
                            loginRequest.username(), loginRequest.password()));
        } catch (AuthenticationException invalidCredentials) {
            loginRateLimiter.recordFailure(attemptKey);
            throw new org.springframework.web.server.ResponseStatusException(
                    HttpStatus.UNAUTHORIZED, "用户名或密码错误。");
        }
        loginRateLimiter.reset(attemptKey);

        request.getSession(true);
        request.changeSessionId();
        SecurityContext context = SecurityContextHolder.createEmptyContext();
        context.setAuthentication(authentication);
        SecurityContextHolder.setContext(context);
        securityContextRepository.saveContext(context, request, response);
        csrfTokenRepository.saveToken(null, request, response);

        return UserResponse.from((MathHubUserPrincipal) authentication.getPrincipal());
    }

    @GetMapping("/me")
    public UserResponse me(Authentication authentication) {
        return UserResponse.from((MathHubUserPrincipal) authentication.getPrincipal());
    }

    @PostMapping("/auth/refresh")
    public UserResponse refresh(Authentication authentication, HttpServletRequest request) {
        HttpSession session = request.getSession(true);
        session.setMaxInactiveInterval(Math.toIntExact(sessionTimeout.toSeconds()));
        return UserResponse.from((MathHubUserPrincipal) authentication.getPrincipal());
    }

    private String attemptKey(String username, HttpServletRequest request) {
        String address = request.getRemoteAddr();
        if (trustForwardedFor) {
            String forwarded = request.getHeader("X-Forwarded-For");
            if (forwarded != null && !forwarded.isBlank()) {
                address = forwarded.split(",")[0].strip();
            }
        }
        return username.strip().toLowerCase(Locale.ROOT) + "|" + address;
    }

    public record LoginRequest(
            @NotBlank @Size(max = 64) String username,
            @NotBlank @Size(max = 256) String password) {}
}
