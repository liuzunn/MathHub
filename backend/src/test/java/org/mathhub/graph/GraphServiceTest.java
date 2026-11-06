package org.mathhub.graph;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mathhub.courses.CourseAuthorizationService;
import org.mockito.ArgumentCaptor;
import org.mockito.InjectMocks;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.web.server.ResponseStatusException;

@ExtendWith(MockitoExtension.class)
@SuppressWarnings("unchecked")
class GraphServiceTest {
    @Mock
    private JdbcTemplate jdbcTemplate;

    @Mock
    private CourseAuthorizationService courseAuthorization;

    @InjectMocks
    private GraphService graphService;

    @Test
    void rejectsUnknownNodeTypeBeforeTouchingTheDatabase() {
        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> graphService.createNode(1L, "banana", "极限", null, 7L));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        verifyNoInteractions(jdbcTemplate);
    }

    @Test
    void rejectsBlankNodeNameBeforeTouchingTheDatabase() {
        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> graphService.createNode(1L, "concept", "   ", null, 7L));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        verifyNoInteractions(jdbcTemplate);
    }

    @Test
    void rejectsSelfLoopEdge() {
        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> graphService.createEdge(5L, 5L, "uses", 7L));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        verifyNoInteractions(jdbcTemplate);
    }

    @Test
    void rejectsUnknownRelationType() {
        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> graphService.createEdge(1L, 2L, "likes", 7L));

        assertEquals(HttpStatus.BAD_REQUEST, error.getStatusCode());
        verifyNoInteractions(jdbcTemplate);
    }

    @Test
    void duplicateEdgeBecomesConflict() {
        when(jdbcTemplate.query(anyString(), any(RowMapper.class), anyLong())).thenReturn(List.of(1L));
        when(jdbcTemplate.update(anyString(), anyLong(), anyLong(), anyString(), anyLong()))
                .thenThrow(new DuplicateKeyException("duplicate edge"));

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> graphService.createEdge(1L, 2L, "uses", 7L));

        assertEquals(HttpStatus.CONFLICT, error.getStatusCode());
    }

    @Test
    void rejectsEdgesBetweenDifferentCourses() {
        when(jdbcTemplate.query(anyString(), any(RowMapper.class), anyLong())).thenAnswer(invocation -> {
            Object argument = invocation.getArgument(2);
            long nodeId = argument instanceof Object[] values ? (Long) values[0] : ((Number) argument).longValue();
            return List.of(nodeId == 1L ? 10L : 20L);
        });

        ResponseStatusException error = assertThrows(ResponseStatusException.class,
                () -> graphService.createEdge(1L, 2L, "uses", 7L));

        assertEquals(HttpStatus.CONFLICT, error.getStatusCode());
    }

    @Test
    void deleteNodeRemovesLinksAndEdgesBeforeTheNode() {
        when(jdbcTemplate.query(anyString(), any(RowMapper.class), anyLong())).thenReturn(List.of(1L));

        graphService.deleteNode(9L, 7L);

        ArgumentCaptor<String> statements = ArgumentCaptor.forClass(String.class);
        verify(jdbcTemplate, times(4)).update(statements.capture(), any(Object[].class));
        List<String> executed = statements.getAllValues();
        assertEquals("DELETE FROM node_resource_links WHERE node_id = ?", executed.get(0));
        assertEquals("DELETE FROM knowledge_edges WHERE source_node_id = ? OR target_node_id = ?", executed.get(1));
        assertEquals("DELETE FROM knowledge_nodes WHERE id = ?", executed.get(2));
        assertEquals("INSERT INTO audit_logs(actor_id, action, target_type, target_id) VALUES(?, ?, ?, ?)", executed.get(3));
    }
}
