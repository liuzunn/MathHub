package org.mathhub.api;

import java.util.ArrayList;
import java.util.List;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.http.HttpStatus;

@RestController
@RequestMapping("/api/v1")
public class CatalogController {
    private final JdbcTemplate jdbc;
    private final PaginationMetrics paginationMetrics;
    public CatalogController(JdbcTemplate jdbc, PaginationMetrics paginationMetrics) {
        this.jdbc = jdbc;
        this.paginationMetrics = paginationMetrics;
    }

    @GetMapping("/competitions")
    public List<Competition> competitions() {
        return jdbc.query("SELECT slug,name,organizer,summary,official_url FROM competitions WHERE status='published' ORDER BY name",
                (r, n) -> new Competition(r.getString("slug"), r.getString("name"), r.getString("organizer"), r.getString("summary"), r.getString("official_url")));
    }
    @GetMapping("/competitions/{slug}")
    public Competition competition(@PathVariable String slug) {
        try { return jdbc.queryForObject("SELECT slug,name,organizer,summary,official_url FROM competitions WHERE slug=? AND status='published'",
                (r, n) -> new Competition(r.getString("slug"), r.getString("name"), r.getString("organizer"), r.getString("summary"), r.getString("official_url")), slug); }
        catch (org.springframework.dao.EmptyResultDataAccessException e) { throw new ResponseStatusException(HttpStatus.NOT_FOUND); }
    }
    @GetMapping("/competitions/{slug}/items")
    public Object competitionItems(
            @PathVariable String slug,
            @RequestParam(required = false) Integer year,
            @RequestParam(required = false) String type,
            @RequestParam(required = false) String page,
            @RequestParam(required = false) String size) {
        PageQuery query = PageQuery.parse(page, size);
        if (!query.paged()) {
            paginationMetrics.recordLegacy("GET /api/v1/competitions/{slug}/items");
        }
        competition(slug);
        StringBuilder from = new StringBuilder("""
                FROM competition_items ci
                JOIN competitions c ON c.id = ci.competition_id
                LEFT JOIN resources r ON r.id = ci.resource_id
                WHERE c.slug = ? AND c.status = 'published' AND ci.visibility = 'public'
                  AND (ci.resource_id IS NULL OR r.status = 'published')
                """);
        List<Object> filters = new ArrayList<>();
        filters.add(slug);
        if (year != null) {
            from.append(" AND ci.year = ?");
            filters.add(year);
        }
        if (type != null && !type.isBlank()) {
            from.append(" AND ci.item_type = ?");
            filters.add(type.strip());
        }
        String select = """
                SELECT ci.id, ci.item_type, ci.title, ci.year, ci.resource_id, r.title AS resource_title, r.mime_type
                """;
        String order = " ORDER BY ci.year DESC, ci.item_type ASC, ci.id ASC";
        if (!query.paged()) {
            List<CompetitionItem> items = jdbc.query(select + from + order,
                    (r, n) -> mapCompetitionItem(r), filters.toArray());
            return PageResponse.legacy(items).unwrap(query);
        }
        Long total = jdbc.queryForObject("SELECT COUNT(*) " + from, Long.class, filters.toArray());
        List<Object> pageArguments = new ArrayList<>(filters);
        pageArguments.add(query.size());
        pageArguments.add(query.offset());
        List<CompetitionItem> items = jdbc.query(select + from + order + " LIMIT ? OFFSET ?",
                (r, n) -> mapCompetitionItem(r), pageArguments.toArray());
        return PageResponse.of(items, total == null ? 0 : total, query).unwrap(query);
    }

    private CompetitionItem mapCompetitionItem(java.sql.ResultSet result) throws java.sql.SQLException {
        return new CompetitionItem(result.getLong("id"), result.getString("item_type"), result.getString("title"),
                result.getObject("year", Integer.class), result.getObject("resource_id", Long.class),
                result.getString("resource_title"), result.getString("mime_type"));
    }

    @GetMapping("/tools")
    public List<Tool> tools() {
        return jdbc.query("SELECT slug,name,category,summary,official_url,icon_key FROM tools WHERE is_published=TRUE ORDER BY sort_order,name",
                (r, n) -> new Tool(r.getString("slug"), r.getString("name"), r.getString("category"), r.getString("summary"), r.getString("official_url"), r.getString("icon_key")));
    }
    @GetMapping("/tools/{slug}")
    public Tool tool(@PathVariable String slug) {
        try { return jdbc.queryForObject("SELECT slug,name,category,summary,official_url,icon_key FROM tools WHERE slug=? AND is_published=TRUE",
                (r, n) -> new Tool(r.getString("slug"), r.getString("name"), r.getString("category"), r.getString("summary"), r.getString("official_url"), r.getString("icon_key")), slug); }
        catch (org.springframework.dao.EmptyResultDataAccessException e) { throw new ResponseStatusException(HttpStatus.NOT_FOUND); }
    }
    public record Competition(String slug,String name,String organizer,String summary,String officialUrl) {}
    public record CompetitionItem(long id,String itemType,String title,Integer year,Long resourceId,String resourceTitle,String mimeType) {}
    public record Tool(String slug,String name,String category,String summary,String officialUrl,String iconKey) {}
}
