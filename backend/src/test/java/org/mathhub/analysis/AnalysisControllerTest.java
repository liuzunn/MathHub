package org.mathhub.analysis;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.startsWith;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.List;
import org.mathhub.api.ApiExceptionHandler;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.SecurityConfig;
import org.mathhub.courses.CourseAuthorizationService;
import org.mathhub.web.TestPrincipals;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.web.server.ResponseStatusException;

@WebMvcTest(AnalysisController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class AnalysisControllerTest {
    private static final ObjectMapper MAPPER = new ObjectMapper();
    private static final MathHubUserPrincipal STUDENT = TestPrincipals.of(7, "student01", "student");
    private static final MathHubUserPrincipal TEACHER = TestPrincipals.of(2, "teacher01", "teacher");

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private AnalysisService service;

    @MockitoBean(name = "analysisAuthorization")
    private AnalysisAuthorizationService analysisAuthorization;

    @MockitoBean(name = "courseAuthorization")
    private CourseAuthorizationService courseAuthorization;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @BeforeEach
    void makeSessionRefreshTransparent() {
        TestPrincipals.stubSessionRefresh(jdbcUserDetailsService);
    }

    private AnalysisViews.DatasetView dataset(long id, Long courseId, String status) throws Exception {
        return new AnalysisViews.DatasetView(id, "满意度调查", courseId, 7L, 120, 6, "a".repeat(64),
                status, null, null, "2026-12-01T08:00:00Z",
                MAPPER.readTree("[{\"name\":\"性别\",\"type\":\"nominal\"}]"));
    }

    private AnalysisViews.RunView runView() throws Exception {
        return new AnalysisViews.RunView(21L, 11L, "auto", "succeeded",
                MAPPER.readTree("{\"methods\":[\"ttest.independent\"]}"),
                MAPPER.readTree("{\"method\":\"independent_t_test\",\"statistics\":{\"p\":0.0076}}"),
                "不同性别的满意度存在显著差异", "qwen2.5", MAPPER.readTree("[]"), 1234L,
                "2026-12-01T08:00:00Z", "2026-12-01T08:00:02Z", null, null);
    }

    @Test
    void anonymousListRequiresLogin() throws Exception {
        mvc.perform(get("/api/v1/analysis/datasets"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_REQUIRED"));
    }

    @Test
    void listWithoutPageParametersStillReturnsEnvelope() throws Exception {
        PageQuery query = new PageQuery(true, 0, PageQuery.DEFAULT_SIZE);
        when(service.list(eq(STUDENT), eq(query), isNull()))
                .thenReturn(PageResponse.of(List.of(dataset(11L, null, "ready")), 2, query));

        mvc.perform(get("/api/v1/analysis/datasets").with(user(STUDENT)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(2))
                .andExpect(jsonPath("$.page").value(0))
                .andExpect(jsonPath("$.size").value(20))
                .andExpect(jsonPath("$.items[0].id").value(11))
                .andExpect(jsonPath("$.items[0].sha256").value("a".repeat(64)))
                .andExpect(jsonPath("$.items[0].variables[0].name").value("性别"));
    }

    @Test
    void listForwardsExplicitPaginationAndCourseFilter() throws Exception {
        PageQuery query = new PageQuery(true, 0, 5);
        when(service.list(eq(STUDENT), eq(query), eq(3L)))
                .thenReturn(PageResponse.of(List.of(dataset(11L, 3L, "ready")), 1, query));

        mvc.perform(get("/api/v1/analysis/datasets").param("size", "5").param("courseId", "3")
                        .with(user(STUDENT)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.size").value(5))
                .andExpect(jsonPath("$.items[0].courseId").value(3));
    }

    @Test
    void invalidPaginationIsRejected() throws Exception {
        mvc.perform(get("/api/v1/analysis/datasets").param("page", "abc").with(user(STUDENT)))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.page").exists());

        verify(service, never()).list(any(), any(), any());
    }

    @Test
    void unauthorizedDatasetAnswersNotFound() throws Exception {
        when(analysisAuthorization.canRead(any(), eq(11L)))
                .thenThrow(new ResponseStatusException(HttpStatus.NOT_FOUND, "数据集不存在。"));

        mvc.perform(get("/api/v1/analysis/datasets/11").with(user(STUDENT)))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.message").value("数据集不存在。"));

        verify(service, never()).get(11L);
    }

    @Test
    void authorizedDatasetIsReturned() throws Exception {
        when(analysisAuthorization.canRead(any(), eq(11L))).thenReturn(true);
        when(service.get(11L)).thenReturn(dataset(11L, null, "ready"));

        mvc.perform(get("/api/v1/analysis/datasets/11").with(user(STUDENT)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(11))
                .andExpect(jsonPath("$.status").value("ready"));
    }

    @Test
    void courseDatasetUploadRequiresCourseManagement() throws Exception {
        when(courseAuthorization.canManageCourse(any(), eq(3L))).thenReturn(false);
        MockMultipartFile file = new MockMultipartFile("file", "data.csv", "text/csv", "性别,分数".getBytes());

        mvc.perform(multipart("/api/v1/analysis/datasets").file(file).param("title", "满意度调查")
                        .param("courseId", "3").with(user(TEACHER)).with(csrf()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("ACCESS_DENIED"));

        verify(service, never()).upload(any(), any(), any(), any());
    }

    @Test
    void personalDatasetUploadSkipsCourseCheck() throws Exception {
        MockMultipartFile file = new MockMultipartFile("file", "data.csv", "text/csv", "性别,分数".getBytes());
        when(service.upload(any(), isNull(), any(), eq(STUDENT))).thenReturn(dataset(12L, null, "ready"));

        mvc.perform(multipart("/api/v1/analysis/datasets").file(file).param("title", "满意度调查")
                        .with(user(STUDENT)).with(csrf()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(12))
                .andExpect(jsonPath("$.courseId").doesNotExist());

        verify(courseAuthorization, never()).canManageCourse(any(), any(Long.class));
    }

    @Test
    void unsupportedDatasetFormatAnswers415() throws Exception {
        MockMultipartFile file = new MockMultipartFile("file", "data.txt", "text/plain", "x".getBytes());
        when(service.upload(any(), isNull(), any(), any()))
                .thenThrow(new ResponseStatusException(HttpStatus.UNSUPPORTED_MEDIA_TYPE, "仅支持 CSV 与 XLSX 数据文件。"));

        mvc.perform(multipart("/api/v1/analysis/datasets").file(file).param("title", "数据")
                        .with(user(STUDENT)).with(csrf()))
                .andExpect(status().isUnsupportedMediaType())
                .andExpect(jsonPath("$.message").value("仅支持 CSV 与 XLSX 数据文件。"));
    }

    @Test
    void oversizedDatasetAnswers413() throws Exception {
        MockMultipartFile file = new MockMultipartFile("file", "data.csv", "text/csv", "性别,分数".getBytes());
        when(service.upload(any(), isNull(), any(), any()))
                .thenThrow(new ResponseStatusException(HttpStatus.PAYLOAD_TOO_LARGE, "数据文件超过 10 MiB 限制。"));

        mvc.perform(multipart("/api/v1/analysis/datasets").file(file).param("title", "数据")
                        .with(user(STUDENT)).with(csrf()))
                .andExpect(status().isPayloadTooLarge())
                .andExpect(jsonPath("$.message").value("数据文件超过 10 MiB 限制。"));
    }

    @Test
    void deleteRequiresCsrfToken() throws Exception {
        when(analysisAuthorization.canManage(any(), eq(11L))).thenReturn(true);

        mvc.perform(delete("/api/v1/analysis/datasets/11").with(user(STUDENT)))
                .andExpect(status().isForbidden());

        verify(service, never()).delete(any(Long.class), any());
    }

    @Test
    void deleteReturnsNoContent() throws Exception {
        when(analysisAuthorization.canManage(any(), eq(11L))).thenReturn(true);

        mvc.perform(delete("/api/v1/analysis/datasets/11").with(user(STUDENT)).with(csrf()))
                .andExpect(status().isNoContent());

        verify(service).delete(11L, STUDENT);
    }

    @Test
    void datasetDownloadSetsAttachmentHeaders() throws Exception {
        when(analysisAuthorization.canRead(any(), eq(11L))).thenReturn(true);
        when(service.download(11L)).thenReturn(new AnalysisService.DownloadView(
                "性别,分数".getBytes(), "成绩 数据.csv", "text/csv"));

        mvc.perform(get("/api/v1/analysis/datasets/11/download").with(user(STUDENT)))
                .andExpect(status().isOk())
                .andExpect(header().string("Content-Type", startsWith("text/csv")))
                .andExpect(header().string("Content-Disposition", startsWith("attachment")))
                .andExpect(header().string("Content-Disposition", containsString("filename*=UTF-8''")));
    }

    @Test
    void datasetRunsListReturnsEnvelope() throws Exception {
        when(analysisAuthorization.canRead(any(), eq(11L))).thenReturn(true);
        PageQuery query = new PageQuery(true, 0, 20);
        when(service.listRuns(11L, query)).thenReturn(PageResponse.of(List.of(runView()), 1, query));

        mvc.perform(get("/api/v1/analysis/datasets/11/runs").with(user(STUDENT)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(1))
                .andExpect(jsonPath("$.page").value(0))
                .andExpect(jsonPath("$.size").value(20))
                .andExpect(jsonPath("$.items[0].id").value(21))
                .andExpect(jsonPath("$.items[0].status").value("succeeded"));
    }

    @Test
    void datasetRunsListValidatesPagination() throws Exception {
        when(analysisAuthorization.canRead(any(), eq(11L))).thenReturn(true);

        mvc.perform(get("/api/v1/analysis/datasets/11/runs").param("size", "1000").with(user(STUDENT)))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.size").exists());

        verify(service, never()).listRuns(any(Long.class), any());
    }

    @Test
    void runStartsAnalysisAndReturnsView() throws Exception {
        when(analysisAuthorization.canRead(any(), eq(11L))).thenReturn(true);
        when(service.run(eq(11L), any(), eq(STUDENT))).thenReturn(runView());

        mvc.perform(post("/api/v1/analysis/datasets/11/runs").with(user(STUDENT)).with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"mode":"auto","goal":"比较不同性别的满意度差异","variables":{"group":"性别"}}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.mode").value("auto"))
                .andExpect(jsonPath("$.status").value("succeeded"))
                .andExpect(jsonPath("$.interpretation").value("不同性别的满意度存在显著差异"))
                .andExpect(jsonPath("$.result.method").value("independent_t_test"));
    }

    @Test
    void runDetailIsReturned() throws Exception {
        when(analysisAuthorization.canReadRun(any(), eq(21L))).thenReturn(true);
        when(service.getRun(21L)).thenReturn(runView());

        mvc.perform(get("/api/v1/analysis/runs/21").with(user(STUDENT)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(21))
                .andExpect(jsonPath("$.datasetId").value(11));
    }

    @Test
    void reportSetsDocxAttachmentHeaders() throws Exception {
        byte[] docx = "PK-docx-bytes".getBytes();
        when(analysisAuthorization.canReadRun(any(), eq(31L))).thenReturn(true);
        when(service.report(31L)).thenReturn(new AnalysisService.ReportView(docx,
                "分析报告-满意度调查-20261201.docx"));

        mvc.perform(get("/api/v1/analysis/runs/31/report").param("format", "docx").with(user(STUDENT)))
                .andExpect(status().isOk())
                .andExpect(header().string("Content-Type", startsWith(AnalysisController.DOCX_MIME)))
                .andExpect(header().string("Content-Disposition", startsWith("attachment")))
                .andExpect(header().string("Content-Disposition", containsString(".docx")))
                .andExpect(header().string("Content-Disposition", containsString("filename*=UTF-8''")));
    }

    @Test
    void reportRequiresReadAuthorization() throws Exception {
        when(analysisAuthorization.canReadRun(any(), eq(31L)))
                .thenThrow(new ResponseStatusException(HttpStatus.NOT_FOUND, "分析记录不存在。"));

        mvc.perform(get("/api/v1/analysis/runs/31/report").with(user(STUDENT)))
                .andExpect(status().isNotFound());

        verify(service, never()).report(31L);
    }

    @Test
    void reportRejectsOtherFormats() throws Exception {
        when(analysisAuthorization.canReadRun(any(), eq(31L))).thenReturn(true);

        mvc.perform(get("/api/v1/analysis/runs/31/report").param("format", "pdf").with(user(STUDENT)))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.message").value("报告格式仅支持 docx。"));
    }

    @Test
    void methodsCatalogIsStatic() throws Exception {
        mvc.perform(get("/api/v1/analysis/methods").with(user(STUDENT)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.schemaVersion").value(AnalysisController.METHODS_SCHEMA_VERSION))
                .andExpect(jsonPath("$.methods", hasSize(13)))
                .andExpect(jsonPath("$.methods[0].id").value("desc.freq"))
                .andExpect(jsonPath("$.methods[3].id").value("ttest.onesample"));
    }
}
