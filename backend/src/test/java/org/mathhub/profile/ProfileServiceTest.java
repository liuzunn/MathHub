package org.mathhub.profile;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.web.server.ResponseStatusException;

@ExtendWith(MockitoExtension.class)
@SuppressWarnings("unchecked")
class ProfileServiceTest {
    private static final long USER_ID = 7L;
    private static final String CURRENT_HASH = "{pbkdf2}stored";

    @Mock
    private JdbcTemplate jdbc;

    @Mock
    private PasswordEncoder passwordEncoder;

    @InjectMocks
    private ProfileService service;

    private static ProfileView view() {
        return new ProfileView(USER_ID, "student01", "刘同学", "student01@example.com",
                List.of("student"), "2026-01-02T03:04:05Z");
    }

    @Test
    void blankDisplayNameIsRejectedWithoutTouchingTheDatabase() {
        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.update(USER_ID, "   ", null, USER_ID));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        verifyNoInteractions(jdbc);
    }

    @Test
    void duplicateEmailBecomesConflict() {
        when(jdbc.queryForObject(contains("LOWER(email)"), eq(Boolean.class), eq("taken@example.com"), eq(USER_ID)))
                .thenReturn(true);

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.update(USER_ID, "刘同学", "taken@example.com", USER_ID));

        assertEquals(HttpStatus.CONFLICT, error.getStatusCode());
        assertEquals("该邮箱已被其他账号使用。", error.getReason());
        verify(jdbc, never()).update(contains("UPDATE users SET display_name"), any(Object[].class));
    }

    @Test
    void updateTrimsValuesAndClearsBlankEmail() {
        when(jdbc.query(contains("GROUP_CONCAT"), any(RowMapper.class), eq(USER_ID)))
                .thenReturn(List.of(view()));

        ProfileView result = service.update(USER_ID, "  刘同学  ", "  ", USER_ID);

        assertEquals("刘同学", result.displayName());
        verify(jdbc).update(contains("UPDATE users SET display_name"), eq("刘同学"), isNull(), eq(USER_ID));
        verify(jdbc).update(contains("INSERT INTO audit_logs"),
                eq(USER_ID), eq("user.profile.updated"), eq(USER_ID), any(String.class));
    }

    @Test
    void wrongCurrentPasswordIsRejected() {
        when(jdbc.query(contains("password_hash"), any(RowMapper.class), eq(USER_ID)))
                .thenReturn(List.of(CURRENT_HASH));
        when(passwordEncoder.matches("wrong-password", CURRENT_HASH)).thenReturn(false);

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.changePassword(USER_ID, "wrong-password", "BrandNewPass2026!", USER_ID));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        assertEquals("当前密码不正确。", error.getReason());
        verify(jdbc, never()).update(anyString(), any(Object[].class));
    }

    @Test
    void shortNewPasswordIsRejectedBeforeEncoding() {
        when(jdbc.query(contains("password_hash"), any(RowMapper.class), eq(USER_ID)))
                .thenReturn(List.of(CURRENT_HASH));
        when(passwordEncoder.matches("CorrectPass2026!", CURRENT_HASH)).thenReturn(true);

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.changePassword(USER_ID, "CorrectPass2026!", "short", USER_ID));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        verify(passwordEncoder, never()).encode(anyString());
    }

    @Test
    void reusingTheCurrentPasswordIsRejected() {
        when(jdbc.query(contains("password_hash"), any(RowMapper.class), eq(USER_ID)))
                .thenReturn(List.of(CURRENT_HASH));
        when(passwordEncoder.matches("CorrectPass2026!", CURRENT_HASH)).thenReturn(true);

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.changePassword(USER_ID, "CorrectPass2026!", "CorrectPass2026!", USER_ID));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        assertEquals("新密码不能与当前密码相同。", error.getReason());
    }

    @Test
    void successfulChangeStoresTheEncodedPasswordAndAudits() {
        when(jdbc.query(contains("password_hash"), any(RowMapper.class), eq(USER_ID)))
                .thenReturn(List.of(CURRENT_HASH));
        when(passwordEncoder.matches("CorrectPass2026!", CURRENT_HASH)).thenReturn(true);
        when(passwordEncoder.encode("BrandNewPass2026!")).thenReturn("{pbkdf2}new");

        service.changePassword(USER_ID, "CorrectPass2026!", "BrandNewPass2026!", USER_ID);

        verify(jdbc).update(contains("UPDATE users SET password_hash"), eq("{pbkdf2}new"), eq(USER_ID));
        verify(jdbc).update(contains("INSERT INTO audit_logs"),
                eq(USER_ID), eq("user.password.changed"), eq(USER_ID), any(String.class));
    }
}
