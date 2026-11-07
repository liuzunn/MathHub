package org.mathhub.admin;

import jakarta.validation.Valid;
import jakarta.validation.constraints.Email;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.List;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.UserResponse;
import org.springframework.http.HttpStatus;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/admin/users")
public class AdminUserController {
    private final AdminUserService adminUserService;

    public AdminUserController(AdminUserService adminUserService) {
        this.adminUserService = adminUserService;
    }

    @GetMapping
    @PreAuthorize("hasAuthority('ROLE_ADMIN')")
    public List<AdminUserService.AdminUserView> list() {
        return adminUserService.list();
    }

    @PostMapping
    @ResponseStatus(HttpStatus.CREATED)
    @PreAuthorize("hasAuthority('ROLE_ADMIN')")
    public UserResponse create(@Valid @RequestBody CreateUserRequest request, Authentication authentication) {
        return adminUserService.create(request, principal(authentication));
    }

    @PatchMapping("/{userId}/status")
    @PreAuthorize("hasAuthority('ROLE_ADMIN')")
    public AdminUserService.AdminUserView updateStatus(
            @PathVariable long userId,
            @Valid @RequestBody UpdateStatusRequest request,
            Authentication authentication) {
        return adminUserService.updateStatus(userId, request.status(), principal(authentication));
    }

    @PutMapping("/{userId}/roles")
    @PreAuthorize("hasAuthority('ROLE_ADMIN')")
    public AdminUserService.AdminUserView updateRoles(
            @PathVariable long userId,
            @Valid @RequestBody UpdateRolesRequest request,
            Authentication authentication) {
        return adminUserService.updateRoles(userId, request.roles(), principal(authentication));
    }

    @PostMapping("/{userId}/password")
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @PreAuthorize("hasAuthority('ROLE_ADMIN')")
    public void resetPassword(
            @PathVariable long userId,
            @Valid @RequestBody ResetPasswordRequest request,
            Authentication authentication) {
        adminUserService.resetPassword(userId, request.password(), principal(authentication));
    }

    private MathHubUserPrincipal principal(Authentication authentication) {
        return (MathHubUserPrincipal) authentication.getPrincipal();
    }

    public record CreateUserRequest(
            @NotBlank @Pattern(regexp = "[A-Za-z0-9_.-]{3,64}") String username,
            @Email @Size(max = 255) String email,
            @NotBlank @Size(max = 120) String displayName,
            @NotBlank @Size(min = 12, max = 256) String password,
            @NotEmpty List<@Pattern(regexp = "student|teacher|admin") String> roles) {}

    public record UpdateStatusRequest(
            @NotBlank @Pattern(regexp = "active|disabled") String status) {}

    public record UpdateRolesRequest(
            @NotEmpty List<@Pattern(regexp = "student|teacher|admin") String> roles) {}

    public record ResetPasswordRequest(
            @NotBlank @Size(min = 12, max = 256) String password) {}
}
