package org.mathhub.api;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.contains;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.junit.jupiter.api.Test;
import org.mathhub.api.PaginationMetrics;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.SecurityConfig;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.core.RowMapper;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(CatalogController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class CatalogControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private JdbcTemplate jdbcTemplate;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @MockitoBean
    private PaginationMetrics paginationMetrics;

    @Test
    void competitionsArePubliclyReadable() throws Exception {
        when(jdbcTemplate.query(anyString(), any(RowMapper.class))).thenReturn(List.of());

        mvc.perform(get("/api/v1/competitions"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isArray());
    }

    @Test
    void toolsArePubliclyReadable() throws Exception {
        when(jdbcTemplate.query(anyString(), any(RowMapper.class))).thenReturn(List.of());

        mvc.perform(get("/api/v1/tools"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isArray());
    }

    @Test
    void unknownCompetitionReturnsNotFound() throws Exception {
        when(jdbcTemplate.queryForObject(contains("FROM competitions WHERE slug=?"), any(RowMapper.class), eq("missing")))
                .thenThrow(new EmptyResultDataAccessException(1));

        mvc.perform(get("/api/v1/competitions/missing"))
                .andExpect(status().isNotFound());
    }

    @Test
    void pagedCompetitionItemsKeepFiltersAndTotal() throws Exception {
        when(jdbcTemplate.queryForObject(contains("FROM competitions WHERE slug=?"), any(RowMapper.class), eq("cmcm")))
                .thenReturn(new CatalogController.Competition("cmcm", "全国大学生数学建模竞赛", "组委会", "简介", null));
        when(jdbcTemplate.queryForObject(contains("COUNT(*)"), eq(Long.class), any(Object[].class))).thenReturn(2L);
        when(jdbcTemplate.query(anyString(), any(RowMapper.class), any(Object[].class)))
                .thenReturn(List.of(new CatalogController.CompetitionItem(
                        1L, "problem", "2024 年 C 题", 2024, null, null, null)));

        mvc.perform(get("/api/v1/competitions/cmcm/items")
                        .param("year", "2024")
                        .param("type", "problem")
                        .param("page", "0")
                        .param("size", "1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(2))
                .andExpect(jsonPath("$.page").value(0))
                .andExpect(jsonPath("$.size").value(1))
                .andExpect(jsonPath("$.items[0].year").value(2024));
    }

    @Test
    void nonNumericYearReturnsValidationError() throws Exception {
        mvc.perform(get("/api/v1/competitions/cmcm/items").param("year", "abc"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.year").exists());
    }

    @Test
    void competitionItemsArePublicAndFilterable() throws Exception {
        when(jdbcTemplate.queryForObject(contains("FROM competitions WHERE slug=?"), any(RowMapper.class), eq("cmcm")))
                .thenReturn(new CatalogController.Competition("cmcm", "全国大学生数学建模竞赛", "组委会", "简介", null));
        when(jdbcTemplate.query(anyString(), any(RowMapper.class), any(Object[].class)))
                .thenReturn(List.of(new CatalogController.CompetitionItem(
                        1L, "problem", "2024 年 C 题：农作物的种植策略", 2024, null, null, null)));

        mvc.perform(get("/api/v1/competitions/cmcm/items").param("year", "2024").param("type", "problem"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].itemType").value("problem"))
                .andExpect(jsonPath("$[0].year").value(2024));
    }
}
