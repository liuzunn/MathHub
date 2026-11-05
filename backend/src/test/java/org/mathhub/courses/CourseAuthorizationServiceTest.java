package org.mathhub.courses;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.authority.SimpleGrantedAuthority;

@ExtendWith(MockitoExtension.class)
class CourseAuthorizationServiceTest {
    @Mock
    private JdbcTemplate jdbcTemplate;

    @InjectMocks
    private CourseAuthorizationService authorizationService;

    @Test
    void unauthenticatedUsersCannotReadCourses() {
        assertFalse(authorizationService.canReadCourse(null, 42L));
        verify(jdbcTemplate, never()).queryForObject(anyString(), eq(Boolean.class), org.mockito.ArgumentMatchers.<Object[]>any());
    }

    @Test
    void courseMembersCanReadTheirCourse() {
        when(jdbcTemplate.queryForObject(anyString(), eq(Boolean.class), eq(42L), eq(7L), eq(7L))).thenReturn(true);

        assertTrue(authorizationService.canReadCourse(authentication(7L, "student"), 42L));
    }

    @Test
    void studentsCannotManageCourses() {
        assertFalse(authorizationService.canManageCourse(authentication(7L, "student"), 42L));
        verify(jdbcTemplate, never()).queryForObject(anyString(), eq(Boolean.class), org.mockito.ArgumentMatchers.<Object[]>any());
    }

    @Test
    void teachersNeedOwnerOrTeacherMembershipToManageCourse() {
        when(jdbcTemplate.queryForObject(anyString(), eq(Boolean.class), eq(42L), eq(7L), eq(7L))).thenReturn(false);

        assertFalse(authorizationService.canManageCourse(authentication(7L, "teacher"), 42L));
    }

    @Test
    void administratorsStillRequireTheCourseToExist() {
        when(jdbcTemplate.queryForObject(anyString(), eq(Boolean.class), eq(42L))).thenReturn(true);

        assertTrue(authorizationService.canReadCourse(authentication(1L, "admin"), 42L));
        assertTrue(authorizationService.canManageCourse(authentication(1L, "admin"), 42L));
    }

    private Authentication authentication(long userId, String role) {
        var authority = new SimpleGrantedAuthority("ROLE_" + role.toUpperCase());
        var principal = new MathHubUserPrincipal(
                userId, "user" + userId, "{pbkdf2}hash", "Test user", true,
                List.of(role), List.of(authority));
        return UsernamePasswordAuthenticationToken.authenticated(principal, null, principal.getAuthorities());
    }
}
