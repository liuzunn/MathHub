package org.mathhub.profile;

import java.util.Arrays;
import java.util.List;

/** Self-service view of the signed-in account; separate from the admin user list. */
public record ProfileView(
        long id,
        String username,
        String displayName,
        String email,
        List<String> roles,
        String createdAt) {

    static List<String> parseRoles(String csv) {
        if (csv == null || csv.isBlank()) {
            return List.of();
        }
        return Arrays.stream(csv.split(","))
                .map(String::strip)
                .filter(role -> !role.isEmpty())
                .distinct()
                .toList();
    }
}
