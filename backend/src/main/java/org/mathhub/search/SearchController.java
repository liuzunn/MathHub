package org.mathhub.search;

import java.util.List;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
public class SearchController {
    private final SearchService searchService;

    public SearchController(SearchService searchService) {
        this.searchService = searchService;
    }

    @GetMapping("/search")
    public SearchService.SearchResult search(
            @RequestParam(required = false) String q,
            @RequestParam(required = false) String type,
            @RequestParam(defaultValue = "5") int limit,
            Authentication authentication) {
        return searchService.search(q, type, limit, principal(authentication));
    }

    @GetMapping("/resources/latest")
    public List<SearchService.ResourceHit> latest(
            @RequestParam(defaultValue = "5") int limit,
            Authentication authentication) {
        return searchService.latestResources(limit, principal(authentication));
    }

    private MathHubUserPrincipal principal(Authentication authentication) {
        return (MathHubUserPrincipal) authentication.getPrincipal();
    }
}
