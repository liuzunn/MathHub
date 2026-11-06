package org.mathhub.graph;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;

import java.util.Collections;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.courses.CourseAuthorizationService;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.authority.SimpleGrantedAuthority;

@ExtendWith(MockitoExtension.class)
@SuppressWarnings("unchecked")
class GraphAuthorizationServiceTest {
    @Mock
    private JdbcTemplate jdbcTemplate;

    @Mock
    private CourseAuthorizationService courseAuthorization;

    @InjectMocks
    private GraphAuthorizationService graphAuthorization;

    @Test
    void unauthenticatedUsersCannotUseTheGraph() {
        assertFalse(graphAuthorization.canReadGraph(null, 42L));
        assertFalse(graphAuthorization.canManageNode(null, 5L));
        assertFalse(graphAuthorization.canManageCourseOrGlobal(null, 42L));
    }

    @Test
    void globalNodesAreAdministratorOnly() {
        when(jdbcTemplate.query(anyString(), any(RowMapper.class), anyLong()))
                .thenReturn(Collections.singletonList((Long) null));

        assertFalse(graphAuthorization.canManageNode(authentication(7L, "teacher"), 5L));
        assertTrue(graphAuthorization.canManageNode(authentication(1L, "admin"), 5L));
    }

    @Test
    void courseNodesFollowCourseManagementRights() {
        when(jdbcTemplate.query(anyString(), any(RowMapper.class), anyLong())).thenReturn(List.of(42L));
        when(courseAuthorization.canManageCourse(any(), eq(42L))).thenReturn(true);

        assertTrue(graphAuthorization.canManageNode(authentication(7L, "teacher"), 5L));
    }

    @Test
    void linkingResourcesAcrossCoursesIsRejected() {
        when(jdbcTemplate.query(anyString(), any(RowMapper.class), anyLong())).thenAnswer(invocation ->
                invocation.getArgument(0, String.class).contains("FROM resources") ? List.of(43L) : List.of(42L));
        when(courseAuthorization.canManageCourse(any(), anyLong())).thenReturn(true);

        assertFalse(graphAuthorization.canLinkResource(authentication(7L, "teacher"), 5L, 9L));
    }

    @Test
    void graphReadDelegatesToCourseAuthorization() {
        when(courseAuthorization.canReadCourse(any(), eq(42L))).thenReturn(true);

        assertTrue(graphAuthorization.canReadGraph(authentication(7L, "student"), 42L));
    }

    private Authentication authentication(long userId, String role) {
        var authority = new SimpleGrantedAuthority("ROLE_" + role.toUpperCase());
        var principal = new MathHubUserPrincipal(
                userId, "user" + userId, "{pbkdf2}hash", "Test user", true,
                List.of(role), List.of(authority));
        return UsernamePasswordAuthenticationToken.authenticated(principal, null, principal.getAuthorities());
    }
}
