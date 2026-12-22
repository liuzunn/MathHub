package org.mathhub.analysis;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.courses.CourseAuthorizationService;
import org.mathhub.web.TestPrincipals;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.web.server.ResponseStatusException;

@ExtendWith(MockitoExtension.class)
class AnalysisAuthorizationServiceTest {
    @Mock
    private JdbcTemplate jdbc;

    @Mock
    private CourseAuthorizationService courseAuthorization;

    @InjectMocks
    private AnalysisAuthorizationService authorizationService;

    private static final MathHubUserPrincipal UPLOADER = TestPrincipals.of(7, "student01", "student");
    private static final MathHubUserPrincipal ADMIN = TestPrincipals.of(1, "admin01", "admin");

    @Test
    void unauthenticatedUsersCannotRead() {
        assertFalse(authorizationService.canRead(null, 11L));
        verifyNoInteractions(jdbc);
    }

    @Test
    void uploaderCanReadOwnPersonalDataset() {
        stubOwner(11L, 7L, null);

        assertTrue(authorizationService.canRead(authentication(UPLOADER), 11L));
        verify(courseAuthorization, never()).canReadCourse(any(), any(Long.class));
    }

    @Test
    void administratorCanReadAnyDataset() {
        stubOwner(11L, 99L, null);

        assertTrue(authorizationService.canRead(authentication(ADMIN), 11L));
    }

    @Test
    void courseMemberCanReadCourseDataset() {
        stubOwner(11L, 99L, 3L);
        when(courseAuthorization.canReadCourse(any(), eq(3L))).thenReturn(true);

        assertTrue(authorizationService.canRead(authentication(UPLOADER), 11L));
    }

    @Test
    void outsiderOfCourseDatasetGetsNotFound() {
        stubOwner(11L, 99L, 3L);
        when(courseAuthorization.canReadCourse(any(), eq(3L))).thenReturn(false);

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> authorizationService.canRead(authentication(UPLOADER), 11L));
        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    @Test
    void otherUsersPersonalDatasetGetsNotFound() {
        stubOwner(11L, 99L, null);

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> authorizationService.canRead(authentication(UPLOADER), 11L));
        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
        verify(courseAuthorization, never()).canReadCourse(any(), any(Long.class));
    }

    @Test
    void missingDatasetGetsNotFound() {
        when(jdbc.queryForObject(anyString(), any(RowMapper.class), eq(99L)))
                .thenThrow(new EmptyResultDataAccessException(1));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> authorizationService.canRead(authentication(UPLOADER), 99L));
        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    @Test
    void uploaderCanManageOwnDataset() {
        stubOwner(11L, 7L, null);

        assertTrue(authorizationService.canManage(authentication(UPLOADER), 11L));
    }

    @Test
    void courseManagerCanManageCourseDataset() {
        stubOwner(11L, 99L, 3L);
        when(courseAuthorization.canManageCourse(any(), eq(3L))).thenReturn(true);

        assertTrue(authorizationService.canManage(authentication(UPLOADER), 11L));
        verify(courseAuthorization, never()).canReadCourse(any(), any(Long.class));
    }

    @Test
    void courseMemberCannotManageCourseDataset() {
        stubOwner(11L, 99L, 3L);
        when(courseAuthorization.canManageCourse(any(), eq(3L))).thenReturn(false);

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> authorizationService.canManage(authentication(UPLOADER), 11L));
        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    @Test
    void courseIdReturnsOwnerCourse() {
        stubOwner(11L, 7L, 3L);

        assertEquals(Long.valueOf(3L), authorizationService.courseId(11L));
    }

    @Test
    void courseIdIsNullForPersonalDataset() {
        stubOwner(11L, 7L, null);

        assertNull(authorizationService.courseId(11L));
    }

    @Test
    void runReadCheckResolvesDataset() {
        when(jdbc.queryForObject(contains("dataset_id FROM analysis_runs"), eq(Long.class), eq(21L)))
                .thenReturn(11L);
        stubOwner(11L, 7L, null);

        assertTrue(authorizationService.canReadRun(authentication(UPLOADER), 21L));
    }

    @Test
    void missingRunGetsNotFound() {
        when(jdbc.queryForObject(contains("dataset_id FROM analysis_runs"), eq(Long.class), eq(21L)))
                .thenThrow(new EmptyResultDataAccessException(1));

        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> authorizationService.canReadRun(authentication(UPLOADER), 21L));
        assertEquals(HttpStatus.NOT_FOUND, exception.getStatusCode());
    }

    private void stubOwner(long datasetId, long uploaderId, Long courseId) {
        when(jdbc.queryForObject(contains("FROM analysis_datasets WHERE id"), any(RowMapper.class), eq(datasetId)))
                .thenReturn(new AnalysisAuthorizationService.DatasetOwner(uploaderId, courseId));
    }

    private Authentication authentication(MathHubUserPrincipal principal) {
        return UsernamePasswordAuthenticationToken.authenticated(principal, null, principal.getAuthorities());
    }
}
