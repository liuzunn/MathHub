package org.mathhub.resources;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import java.io.IOException;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mathhub.ai.AiInternalClient;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.web.server.ResponseStatusException;

@ExtendWith(MockitoExtension.class)
@SuppressWarnings("unchecked")
class ResourceServiceTest {
    private static final long RESOURCE_ID = 42L;
    private static final long COURSE_ID = 3L;
    private static final long TEACHER_ID = 7L;
    private static final String JOB_STARTED = "UPDATE ingestion_jobs SET status='running', attempts=attempts+1, error_code=NULL, started_at=UTC_TIMESTAMP(), finished_at=NULL WHERE resource_id=?";
    private static final String JOB_FINISHED = "UPDATE ingestion_jobs SET status=?, error_code=?, finished_at=UTC_TIMESTAMP() WHERE resource_id=?";

    @Mock
    private JdbcTemplate jdbc;

    @Mock
    private LocalFileStorage storage;

    @Mock
    private AiInternalClient ai;

    private ResourceService service;

    @BeforeEach
    void setUp() {
        service = new ResourceService(jdbc, storage, ai, 50L * 1024 * 1024);
    }

    @Test
    void publishMarksResourceAndJobFailedWhenParsingFails() throws Exception {
        when(jdbc.queryForObject(anyString(), any(RowMapper.class), anyLong())).thenReturn(resource("ready"));
        when(storage.resolve(any())).thenReturn(Path.of("lecture.pdf"));
        when(ai.parse(eq(RESOURCE_ID), any(), eq("lecture.pdf"))).thenThrow(new IOException("ai service unavailable"));

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.publish(RESOURCE_ID, teacher()));

        assertEquals(HttpStatus.INTERNAL_SERVER_ERROR, error.getStatusCode());
        assertTrue(error.getReason().contains("解析失败"));
        verify(jdbc).update(JOB_STARTED, RESOURCE_ID);
        verify(jdbc).update("UPDATE resources SET status='failed' WHERE id=?", RESOURCE_ID);
        verify(jdbc).update(JOB_FINISHED, "failed", "PARSE_FAILED", RESOURCE_ID);
        verify(jdbc, never()).update("UPDATE resources SET status='published' WHERE id=?", RESOURCE_ID);
        verify(jdbc, never()).update("DELETE FROM resource_chunks WHERE resource_id=?", RESOURCE_ID);
    }

    @Test
    void publishMarksJobFailedWithIndexFailureCode() throws Exception {
        when(jdbc.queryForObject(anyString(), any(RowMapper.class), anyLong())).thenReturn(resource("ready"));
        when(storage.resolve(any())).thenReturn(Path.of("lecture.pdf"));
        when(ai.parse(eq(RESOURCE_ID), any(), eq("lecture.pdf"))).thenAnswer(invocation -> chunksPayload());
        doThrow(new IllegalStateException("vector store down")).when(ai).index(anyList());

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.publish(RESOURCE_ID, teacher()));

        assertEquals(HttpStatus.INTERNAL_SERVER_ERROR, error.getStatusCode());
        verify(jdbc).update("UPDATE resources SET status='failed' WHERE id=?", RESOURCE_ID);
        verify(jdbc).update(JOB_FINISHED, "failed", "INDEX_FAILED", RESOURCE_ID);
    }

    @Test
    void publishRejectsResourcesThatAreNotPublishable() throws Exception {
        when(jdbc.queryForObject(anyString(), any(RowMapper.class), anyLong())).thenReturn(resource("published"));

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.publish(RESOURCE_ID, teacher()));

        assertEquals(HttpStatus.CONFLICT, error.getStatusCode());
        verify(ai, never()).parse(anyLong(), any(), anyString());
    }

    @Test
    void retryAfterFailurePublishesTheResourceAgain() throws Exception {
        when(jdbc.queryForObject(anyString(), any(RowMapper.class), anyLong()))
                .thenReturn(resource("failed"), resource("ready"), resource("published"));
        when(storage.resolve(any())).thenReturn(Path.of("lecture.pdf"));
        when(ai.parse(eq(RESOURCE_ID), any(), eq("lecture.pdf"))).thenAnswer(invocation -> chunksPayload());

        ResourceService.ResourceView view = service.retry(RESOURCE_ID, teacher());

        assertEquals("published", view.status());
        verify(jdbc).update("UPDATE resources SET status='ready' WHERE id=?", RESOURCE_ID);
        verify(jdbc).update(JOB_STARTED, RESOURCE_ID);
        verify(jdbc).update("DELETE FROM resource_chunks WHERE resource_id=?", RESOURCE_ID);
        verify(ai).index(anyList());
        verify(jdbc).update(JOB_FINISHED, "succeeded", null, RESOURCE_ID);
        verify(jdbc).update("UPDATE resources SET status='published' WHERE id=?", RESOURCE_ID);
    }

    @Test
    void retryRejectsResourcesThatNeverFailed() throws Exception {
        when(jdbc.queryForObject(anyString(), any(RowMapper.class), anyLong())).thenReturn(resource("ready"));

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.retry(RESOURCE_ID, teacher()));

        assertEquals(HttpStatus.CONFLICT, error.getStatusCode());
        verify(ai, never()).parse(anyLong(), any(), anyString());
    }

    @Test
    void latestIngestionReturnsNotFoundWithoutJobs() {
        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> service.latestIngestion(RESOURCE_ID));

        assertEquals(HttpStatus.NOT_FOUND, error.getStatusCode());
    }

    private ResourceService.ResourceView resource(String status) {
        return new ResourceService.ResourceView(RESOURCE_ID, COURSE_ID, TEACHER_ID, "第一讲", "pdf",
                "application/pdf", 2048L, "course", status, "checksum", "2026-01-01T00:00:00Z");
    }

    private Map<?, ?> chunksPayload() {
        return Map.of("chunks", List.of(Map.of(
                "text", "极限的定义",
                "locator_type", "page",
                "locator_value", "1",
                "content_hash", "abc123")));
    }

    private MathHubUserPrincipal teacher() {
        var authority = new SimpleGrantedAuthority("ROLE_TEACHER");
        return new MathHubUserPrincipal(TEACHER_ID, "teacher1", "{pbkdf2}hash", "Teacher One", true,
                List.of("teacher"), List.of(authority));
    }
}
