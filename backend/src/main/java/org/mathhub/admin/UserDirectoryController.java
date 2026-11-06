package org.mathhub.admin;

import java.util.List;
import org.mathhub.auth.UserResponse;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/users")
public class UserDirectoryController {
    private final UserQueryService userQueryService;

    public UserDirectoryController(UserQueryService userQueryService) {
        this.userQueryService = userQueryService;
    }

    @GetMapping
    @PreAuthorize("hasAnyAuthority('ROLE_TEACHER','ROLE_ADMIN')")
    public List<UserResponse> listUsers(@RequestParam(required = false) String role) {
        return userQueryService.listUsers(role);
    }
}
