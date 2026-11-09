package org.mathhub.profile;

import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.servlet.http.HttpSession;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.util.Locale;
import org.mathhub.auth.ActionRateLimitedException;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.LoginRateLimiter;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContext;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.web.context.SecurityContextRepository;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

/**
 * Self-service account endpoints. Every operation runs against the authenticated principal only, so
 * no role check is needed beyond "is signed in".
 */
@RestController
@RequestMapping("/api/v1/me")
public class ProfileController {
    private final ProfileService profileService;
    private final JdbcUserDetailsService userDetailsService;
    private final SecurityContextRepository securityContextRepository;
    private final LoginRateLimiter rateLimiter;
    private final boolean trustForwardedFor;

    public ProfileController(
            ProfileService profileService,
            JdbcUserDetailsService userDetailsService,
            SecurityContextRepository securityContextRepository,
            LoginRateLimiter rateLimiter,
            @Value("${mathhub.auth.trust-forwarded-for:false}") boolean trustForwardedFor) {
        this.profileService = profileService;
        this.userDetailsService = userDetailsService;
        this.securityContextRepository = securityContextRepository;
        this.rateLimiter = rateLimiter;
        this.trustForwardedFor = trustForwardedFor;
    }

    @GetMapping("/profile")
    public ProfileView profile(Authentication authentication) {
        return profileService.find(principal(authentication).getId());
    }

    @PatchMapping("/profile")
    public ProfileView update(
            @Valid @RequestBody UpdateProfileRequest request,
            Authentication authentication,
            HttpServletRequest httpRequest,
            HttpServletResponse httpResponse) {
        MathHubUserPrincipal current = principal(authentication);
        ProfileView updated = profileService.update(
                current.getId(), request.displayName(), request.email(), current.getId());
        refreshPrincipal(authentication, httpRequest, httpResponse);
        return updated;
    }

    @PostMapping("/password")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    public void changePassword(
            @Valid @RequestBody ChangePasswordRequest request,
            Authentication authentication,
            HttpServletRequest httpRequest) {
        MathHubUserPrincipal current = principal(authentication);
        String attemptKey = "password|" + current.getId() + "|" + clientAddress(httpRequest);
        long retryAfter = rateLimiter.retryAfterSeconds(attemptKey);
        if (retryAfter > 0) {
            throw new ActionRateLimitedException(retryAfter);
        }
        try {
            profileService.changePassword(
                    current.getId(), request.currentPassword(), request.newPassword(), current.getId());
        } catch (ResponseStatusException failure) {
            if (failure.getStatusCode().value() == HttpStatus.BAD_REQUEST.value()) {
                rateLimiter.recordFailure(attemptKey);
            }
            throw failure;
        }
        rateLimiter.reset(attemptKey);
        // Rotate the session id so a pre-existing session fixation cannot survive a credential change.
        HttpSession session = httpRequest.getSession(false);
        if (session != null) {
            httpRequest.changeSessionId();
        }
    }

    private void refreshPrincipal(
            Authentication authentication,
            HttpServletRequest request,
            HttpServletResponse response) {
        MathHubUserPrincipal refreshed = (MathHubUserPrincipal) userDetailsService
                .loadUserByUsername(principal(authentication).getUsername());
        UsernamePasswordAuthenticationToken updated = UsernamePasswordAuthenticationToken.authenticated(
                refreshed, authentication.getCredentials(), refreshed.getAuthorities());
        updated.setDetails(authentication.getDetails());
        SecurityContext context = SecurityContextHolder.createEmptyContext();
        context.setAuthentication(updated);
        SecurityContextHolder.setContext(context);
        securityContextRepository.saveContext(context, request, response);
    }

    private MathHubUserPrincipal principal(Authentication authentication) {
        return (MathHubUserPrincipal) authentication.getPrincipal();
    }

    private String clientAddress(HttpServletRequest request) {
        String address = request.getRemoteAddr();
        if (trustForwardedFor) {
            String forwarded = request.getHeader("X-Forwarded-For");
            if (forwarded != null && !forwarded.isBlank()) {
                address = forwarded.split(",")[0].strip();
            }
        }
        return address == null ? "" : address.toLowerCase(Locale.ROOT);
    }

    public record UpdateProfileRequest(
            @NotBlank @Size(max = 120) String displayName,
            @Email @Size(max = 255) String email) {}

    public record ChangePasswordRequest(
            @NotBlank @Size(max = 256) String currentPassword,
            @NotBlank @Size(min = ProfileService.MIN_PASSWORD_LENGTH, max = 256) String newPassword) {}
}
