package org.mathhub.auth;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import jakarta.servlet.http.HttpSession;
import java.io.IOException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContext;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.core.userdetails.UserDetails;
import org.springframework.security.core.userdetails.UsernameNotFoundException;
import org.springframework.security.web.context.SecurityContextRepository;
import org.springframework.web.filter.OncePerRequestFilter;

public final class UserSessionRefreshFilter extends OncePerRequestFilter {
    private final JdbcUserDetailsService userDetailsService;
    private final SecurityContextRepository securityContextRepository;

    public UserSessionRefreshFilter(
            JdbcUserDetailsService userDetailsService,
            SecurityContextRepository securityContextRepository) {
        this.userDetailsService = userDetailsService;
        this.securityContextRepository = securityContextRepository;
    }

    @Override
    protected void doFilterInternal(
            HttpServletRequest request,
            HttpServletResponse response,
            FilterChain filterChain) throws ServletException, IOException {
        Authentication authentication = SecurityContextHolder.getContext().getAuthentication();
        if (authentication != null
                && authentication.isAuthenticated()
                && authentication.getPrincipal() instanceof MathHubUserPrincipal principal) {
            refreshOrExpire(request, response, authentication, principal);
        }
        filterChain.doFilter(request, response);
    }

    private void refreshOrExpire(
            HttpServletRequest request,
            HttpServletResponse response,
            Authentication authentication,
            MathHubUserPrincipal principal) {
        UserDetails currentDetails;
        try {
            currentDetails = userDetailsService.loadUserByUsername(principal.getUsername());
        } catch (UsernameNotFoundException missingUser) {
            expireSession(request);
            return;
        }

        if (!currentDetails.isEnabled()) {
            expireSession(request);
            return;
        }

        if (!principal.getAuthorities().equals(currentDetails.getAuthorities())) {
            UsernamePasswordAuthenticationToken updated = UsernamePasswordAuthenticationToken.authenticated(
                    currentDetails, null, currentDetails.getAuthorities());
            updated.setDetails(authentication.getDetails());
            SecurityContext context = SecurityContextHolder.getContext();
            context.setAuthentication(updated);
            securityContextRepository.saveContext(context, request, response);
        }
    }

    private void expireSession(HttpServletRequest request) {
        SecurityContextHolder.clearContext();
        HttpSession session = request.getSession(false);
        if (session != null) {
            session.invalidate();
        }
    }
}
