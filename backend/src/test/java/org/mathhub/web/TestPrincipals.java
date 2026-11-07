package org.mathhub.web;

import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.when;

import java.util.Arrays;
import java.util.List;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.core.userdetails.UsernameNotFoundException;

/** Builds the same principal shape the application uses, so controller casts and role checks stay realistic. */
public final class TestPrincipals {
    private TestPrincipals() {
    }

    public static MathHubUserPrincipal of(long id, String username, String... roles) {
        List<GrantedAuthority> authorities = Arrays.stream(roles)
                .map(role -> (GrantedAuthority) new SimpleGrantedAuthority("ROLE_" + role.toUpperCase()))
                .toList();
        return new MathHubUserPrincipal(id, username, "{noop}unused", username, true, List.of(roles), authorities);
    }

    /**
     * The session refresh filter reloads the current account on every request. In a controller slice
     * the lookup is mocked, so answer with the authenticated principal to keep the filter transparent.
     */
    public static void stubSessionRefresh(JdbcUserDetailsService userDetailsService) {
        when(userDetailsService.loadUserByUsername(anyString())).thenAnswer(invocation -> {
            Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
            if (authentication != null
                    && authentication.getPrincipal() instanceof MathHubUserPrincipal principal
                    && principal.getUsername().equals(invocation.getArgument(0))) {
                return principal;
            }
            throw new UsernameNotFoundException("not found");
        });
    }
}
