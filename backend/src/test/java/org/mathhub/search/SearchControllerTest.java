package org.mathhub.search;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mathhub.api.ApiExceptionHandler;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.SecurityConfig;
import org.mathhub.web.TestPrincipals;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(SearchController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class SearchControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private SearchService searchService;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @BeforeEach
    void makeSessionRefreshTransparent() {
        TestPrincipals.stubSessionRefresh(jdbcUserDetailsService);
    }

    @Test
    void anonymousCannotSearch() throws Exception {
        mvc.perform(get("/api/v1/search").param("q", "线性规划"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_REQUIRED"));
    }

    @Test
    void searchReturnsGroupedHits() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        SearchService.SearchResult result = new SearchService.SearchResult(
                "线性规划",
                List.of(new SearchService.CourseHit(4L, "MATH101", "数学建模方法与实践", "课程简介")),
                List.of(new SearchService.ResourceHit(6L, 4L, "数学建模方法与实践", "线性规划讲义",
                        "application/pdf", "2026-11-01T08:00:00Z")),
                List.of(new SearchService.CompetitionHit("cmcm", "全国大学生数学建模竞赛", "组委会", "简介")),
                List.of(new SearchService.ToolHit("python", "Python", "编程计算", "语言")),
                List.of(new SearchService.NodeHit(1L, "concept", "线性规划", 4L, "数学建模方法与实践")));
        when(searchService.search(eq("线性规划"), isNull(), eq(5), eq(student))).thenReturn(result);

        mvc.perform(get("/api/v1/search").param("q", "线性规划").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.query").value("线性规划"))
                .andExpect(jsonPath("$.courses[0].title").value("数学建模方法与实践"))
                .andExpect(jsonPath("$.resources[0].courseTitle").value("数学建模方法与实践"))
                .andExpect(jsonPath("$.competitions[0].slug").value("cmcm"))
                .andExpect(jsonPath("$.nodes[0].name").value("线性规划"));
    }

    @Test
    void typeFilterIsForwarded() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(searchService.search(eq("Python"), eq("tool"), eq(10), eq(student)))
                .thenReturn(new SearchService.SearchResult("Python", List.of(), List.of(), List.of(),
                        List.of(new SearchService.ToolHit("python", "Python", "编程计算", "语言")), List.of()));

        mvc.perform(get("/api/v1/search")
                        .param("q", "Python")
                        .param("type", "tool")
                        .param("limit", "10")
                        .with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.tools[0].slug").value("python"))
                .andExpect(jsonPath("$.courses").isEmpty());
    }

    @Test
    void latestResourcesAreReturned() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(searchService.latestResources(eq(5), eq(student))).thenReturn(List.of(
                new SearchService.ResourceHit(6L, 4L, "数学建模方法与实践", "线性规划讲义",
                        "application/pdf", "2026-11-01T08:00:00Z")));

        mvc.perform(get("/api/v1/resources/latest").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].id").value(6))
                .andExpect(jsonPath("$[0].courseId").value(4));
    }
}
