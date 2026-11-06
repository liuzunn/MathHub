package org.mathhub.courses;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.startsWith;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.web.server.ResponseStatusException;

@ExtendWith(MockitoExtension.class)
@SuppressWarnings("unchecked")
class CourseMemberServiceTest {
    private static final long COURSE_ID = 3L;
    private static final long USER_ID = 7L;
    private static final long ACTOR_ID = 1L;

    @Mock
    private JdbcTemplate jdbc;

    @InjectMocks
    private CourseMemberService service;

    @Test
    void rejectsRolesOutsideStudentAndTeacher() {
        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.addMember(COURSE_ID, USER_ID, "admin", teacher()));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        verifyNoInteractions(jdbc);
    }

    @Test
    void duplicateMemberBecomesConflict() {
        when(jdbc.queryForObject(contains("FROM courses"), eq(Boolean.class), eq(COURSE_ID))).thenReturn(true);
        when(jdbc.queryForObject(contains("FROM users"), eq(Boolean.class), eq(USER_ID))).thenReturn(true);
        when(jdbc.queryForObject(contains("FROM user_roles"), eq(Boolean.class), eq(USER_ID), eq("student"))).thenReturn(true);
        when(jdbc.queryForObject(contains("FROM course_members"), eq(Boolean.class), eq(COURSE_ID), eq(USER_ID))).thenReturn(true);

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.addMember(COURSE_ID, USER_ID, "student", teacher()));

        assertEquals(HttpStatus.CONFLICT, error.getStatusCode());
        assertEquals("该用户已在课程中。", error.getReason());
        verify(jdbc, never()).update(contains("INSERT INTO course_members"), any(Object[].class));
    }

    @Test
    void rejectsUsersWithoutTheRequestedRole() {
        when(jdbc.queryForObject(contains("FROM courses"), eq(Boolean.class), eq(COURSE_ID))).thenReturn(true);
        when(jdbc.queryForObject(contains("FROM users"), eq(Boolean.class), eq(USER_ID))).thenReturn(true);
        when(jdbc.queryForObject(contains("FROM user_roles"), eq(Boolean.class), eq(USER_ID), eq("teacher"))).thenReturn(false);

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.addMember(COURSE_ID, USER_ID, "teacher", teacher()));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        assertEquals("该用户没有对应的课程角色。", error.getReason());
    }

    @Test
    void removingANonMemberReturnsNotFound() {
        when(jdbc.update(contains("DELETE FROM course_members"), eq(COURSE_ID), eq(USER_ID))).thenReturn(0);

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.removeMember(COURSE_ID, USER_ID, teacher()));

        assertEquals(HttpStatus.NOT_FOUND, error.getStatusCode());
        assertEquals("该用户不是课程成员。", error.getReason());
        verify(jdbc, never()).update(startsWith("INSERT INTO audit_logs"), any(Object[].class));
    }

    @Test
    void addsStudentMemberAndWritesAuditLog() {
        when(jdbc.queryForObject(contains("FROM courses"), eq(Boolean.class), eq(COURSE_ID))).thenReturn(true);
        when(jdbc.queryForObject(contains("FROM users"), eq(Boolean.class), eq(USER_ID))).thenReturn(true);
        when(jdbc.queryForObject(contains("FROM user_roles"), eq(Boolean.class), eq(USER_ID), eq("student"))).thenReturn(true);
        when(jdbc.queryForObject(contains("FROM course_members"), eq(Boolean.class), eq(COURSE_ID), eq(USER_ID))).thenReturn(false);
        when(jdbc.queryForObject(contains("username, display_name"), any(RowMapper.class), eq(USER_ID)))
                .thenReturn(new CourseMemberService.CourseMemberView(USER_ID, "alice", "Alice", "student"));

        CourseMemberService.CourseMemberView view = service.addMember(COURSE_ID, USER_ID, "student", teacher());

        assertEquals(USER_ID, view.userId());
        assertEquals("Alice", view.displayName());
        assertEquals("student", view.memberRole());
        verify(jdbc).update("INSERT INTO course_members(course_id,user_id,member_role) VALUES(?,?,?)",
                COURSE_ID, USER_ID, "student");
        verify(jdbc).update(startsWith("INSERT INTO audit_logs"), eq(ACTOR_ID), eq("course.member.added"),
                eq(COURSE_ID), anyString());
    }

    private MathHubUserPrincipal teacher() {
        var authority = new SimpleGrantedAuthority("ROLE_TEACHER");
        return new MathHubUserPrincipal(ACTOR_ID, "teacher1", "{pbkdf2}hash", "Teacher One", true,
                List.of("teacher"), List.of(authority));
    }
}
