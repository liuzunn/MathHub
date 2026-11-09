package org.mathhub.admin;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.web.server.ResponseStatusException;

@ExtendWith(MockitoExtension.class)
@SuppressWarnings("unchecked")
class AdminCourseServiceTest {
    private static final long COURSE_ID = 4L;
    private static final long ACTOR_ID = 1L;

    @Mock
    private JdbcTemplate jdbc;

    @InjectMocks
    private AdminCourseService service;

    private static AdminCourseService.AdminCourseView course(long ownerId) {
        return new AdminCourseService.AdminCourseView(COURSE_ID, "MATH101", "数学建模方法与实践",
                ownerId, "audit-teacher", "王老师", "published", 3L, "2026-01-02T03:04:05Z");
    }

    @Test
    void legacyListSkipsTheCountQuery() {
        when(jdbc.query(contains("FROM courses c"), any(RowMapper.class), any(Object[].class)))
                .thenReturn(List.of(course(2L)));

        PageResponse<AdminCourseService.AdminCourseView> response = service.list(PageQuery.legacy(), null, null);

        assertEquals(1, response.items().size());
        verify(jdbc, never()).queryForObject(contains("COUNT(*)"), eq(Long.class), any(Object[].class));
    }

    @Test
    void pagedListReturnsTotalAndFilters() {
        PageQuery query = new PageQuery(true, 1, 5);
        when(jdbc.queryForObject(contains("COUNT(*)"), eq(Long.class), any(Object[].class))).thenReturn(7L);
        when(jdbc.query(contains("LIMIT ? OFFSET ?"), any(RowMapper.class), any(Object[].class)))
                .thenReturn(List.of(course(2L)));

        PageResponse<AdminCourseService.AdminCourseView> response = service.list(query, "数学", "published");

        assertEquals(7, response.total());
        assertEquals(1, response.page());
        assertEquals(5, response.size());
        assertEquals(1, response.items().size());
    }

    @Test
    void unknownCourseCannotChangeOwner() {
        when(jdbc.query(contains("FROM courses c"), any(RowMapper.class), any(Object[].class)))
                .thenReturn(List.of());

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.changeOwner(COURSE_ID, 8L, ACTOR_ID));

        assertEquals(HttpStatus.NOT_FOUND, error.getStatusCode());
        verify(jdbc, never()).update(contains("UPDATE courses"), any(Object[].class));
    }

    @Test
    void sameOwnerIsRejectedAsConflict() {
        when(jdbc.query(contains("FROM courses c"), any(RowMapper.class), any(Object[].class)))
                .thenReturn(List.of(course(8L)));

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.changeOwner(COURSE_ID, 8L, ACTOR_ID));

        assertEquals(HttpStatus.CONFLICT, error.getStatusCode());
        verify(jdbc, never()).update(contains("UPDATE courses"), any(Object[].class));
    }

    @Test
    void ineligibleOwnerIsRejected() {
        when(jdbc.query(contains("FROM courses c"), any(RowMapper.class), any(Object[].class)))
                .thenReturn(List.of(course(2L)));
        when(jdbc.queryForObject(contains("r.code IN ('teacher', 'admin')"), eq(Boolean.class), eq(9L)))
                .thenReturn(false);

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.changeOwner(COURSE_ID, 9L, ACTOR_ID));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        verify(jdbc, never()).update(contains("UPDATE courses"), any(Object[].class));
    }

    @Test
    void ownerChangeUpdatesTheCourseAndWritesAudit() {
        when(jdbc.query(contains("FROM courses c"), any(RowMapper.class), any(Object[].class)))
                .thenReturn(List.of(course(2L)))
                .thenReturn(List.of(course(8L)));
        when(jdbc.queryForObject(contains("r.code IN ('teacher', 'admin')"), eq(Boolean.class), eq(8L)))
                .thenReturn(true);

        AdminCourseService.AdminCourseView updated = service.changeOwner(COURSE_ID, 8L, ACTOR_ID);

        assertEquals(8L, updated.ownerId());
        verify(jdbc).update(contains("UPDATE courses SET owner_id"), eq(8L), eq(COURSE_ID));
        verify(jdbc).update(contains("course.owner.changed"), eq(ACTOR_ID), eq(COURSE_ID), any(String.class));
    }
}
