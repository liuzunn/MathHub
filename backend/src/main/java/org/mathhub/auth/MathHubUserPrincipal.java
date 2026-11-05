package org.mathhub.auth;

import java.util.List;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.userdetails.UserDetails;

public final class MathHubUserPrincipal implements UserDetails {
    private final long id;
    private final String username;
    private final String passwordHash;
    private final String displayName;
    private final boolean enabled;
    private final List<String> roleCodes;
    private final List<GrantedAuthority> authorities;

    public MathHubUserPrincipal(
            long id,
            String username,
            String passwordHash,
            String displayName,
            boolean enabled,
            List<String> roleCodes,
            List<GrantedAuthority> authorities) {
        this.id = id;
        this.username = username;
        this.passwordHash = passwordHash;
        this.displayName = displayName;
        this.enabled = enabled;
        this.roleCodes = List.copyOf(roleCodes);
        this.authorities = List.copyOf(authorities);
    }

    public long getId() {
        return id;
    }

    public String getDisplayName() {
        return displayName;
    }

    public List<String> getRoleCodes() {
        return roleCodes;
    }

    @Override
    public List<GrantedAuthority> getAuthorities() {
        return authorities;
    }

    @Override
    public String getPassword() {
        return passwordHash;
    }

    @Override
    public String getUsername() {
        return username;
    }

    @Override
    public boolean isAccountNonExpired() {
        return true;
    }

    @Override
    public boolean isAccountNonLocked() {
        return true;
    }

    @Override
    public boolean isCredentialsNonExpired() {
        return true;
    }

    @Override
    public boolean isEnabled() {
        return enabled;
    }
}
