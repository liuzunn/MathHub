package org.mathhub.search;

import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.Mockito.mock;

import java.util.List;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.web.TestPrincipals;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.server.ResponseStatusException;

class SearchServiceTest {

    private final SearchService service = new SearchService(mock(JdbcTemplate.class));

    @Test
    void blankQueryReturnsEmptyGroupsWithoutHittingTheDatabase() {
        MathHubUserPrincipal user = TestPrincipals.of(7, "student01", "student");
        SearchService.SearchResult result = service.search("  ", null, 5, user);
        assertTrue(result.courses().isEmpty());
        assertTrue(result.resources().isEmpty());
        assertTrue(result.competitions().isEmpty());
        assertTrue(result.tools().isEmpty());
        assertTrue(result.nodes().isEmpty());
    }

    @Test
    void invalidLimitIsRejected() {
        MathHubUserPrincipal user = TestPrincipals.of(7, "student01", "student");
        ResponseStatusException tooSmall = assertThrows(ResponseStatusException.class,
                () -> service.search("线性", null, 0, user));
        ResponseStatusException tooLarge = assertThrows(ResponseStatusException.class,
                () -> service.latestResources(21, user));
        assertTrue(tooSmall.getStatusCode().isSameCodeAs(HttpStatus.BAD_REQUEST));
        assertTrue(tooLarge.getStatusCode().isSameCodeAs(HttpStatus.BAD_REQUEST));
    }

    @Test
    void invalidTypeIsRejectedEvenWithBlankQuery() {
        MathHubUserPrincipal user = TestPrincipals.of(7, "student01", "student");
        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.search("  ", "unknown", 5, user));
        assertTrue(exception.getStatusCode().isSameCodeAs(HttpStatus.BAD_REQUEST));
    }

    @Test
    void invalidTypeIsRejectedBeforeQuerying() {
        MathHubUserPrincipal user = TestPrincipals.of(7, "student01", "student");
        ResponseStatusException exception = assertThrows(ResponseStatusException.class,
                () -> service.search("线性", "unknown", 5, user));
        assertTrue(exception.getStatusCode().isSameCodeAs(HttpStatus.BAD_REQUEST));
    }
}