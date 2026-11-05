package org.mathhub.auth;

import java.util.List;

public record UserResponse(long id, String username, String displayName, List<String> roles) {
    public static UserResponse from(MathHubUserPrincipal principal) {
        return new UserResponse(principal.getId(), principal.getUsername(), principal.getDisplayName(), principal.getRoleCodes());
    }
}
