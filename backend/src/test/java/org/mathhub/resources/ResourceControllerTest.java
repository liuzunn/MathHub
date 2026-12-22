package org.mathhub.resources;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyLong;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import org.mathhub.api.ApiExceptionHandler;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.api.PaginationMetrics;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.SecurityConfig;
import org.mathhub.courses.CourseAuthorizationService;
import org.mathhub.web.TestPrincipals;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(ResourceController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class ResourceControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private ResourceService resourceService;

    @MockitoBean(name = "resourceAuthorization")
    private ResourceAuthorizationService resourceAuthorization;

    @MockitoBean(name = "courseAuthorization")
    private CourseAuthorizationService courseAuthorization;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @MockitoBean
    private PaginationMetrics paginationMetrics;

    @BeforeEach
    void makeSessionRefreshTransparent() {
        TestPrincipals.stubSessionRefresh(jdbcUserDetailsService);
    }

    @TempDir
    Path uploadDirectory;

    private ResourceService.ResourceView resource(String mimeType, String status) {
        return new ResourceService.ResourceView(5L, 3L, 2L, "第一讲 线性规划", "pdf", mimeType, 2048L,
                "course", status, "checksum", "2026-11-01T08:00:00Z");
    }

    @Test
    void resourceListKeepsLegacyArrayShape() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(courseAuthorization.canReadCourse(any(), eq(3L))).thenReturn(true);
        when(resourceService.listForCourse(3L, student, PageQuery.legacy(), null, null))
                .thenReturn(PageResponse.legacy(List.of(resource("application/pdf", "published"))));

        mvc.perform(get("/api/v1/courses/3/resources").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].title").value("第一讲 线性规划"))
                .andExpect(jsonPath("$[0].mimeType").value("application/pdf"));
    }

    @Test
    void pagedResourceListReturnsEnvelope() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        PageQuery query = new PageQuery(true, 1, 2);
        when(courseAuthorization.canReadCourse(any(), eq(3L))).thenReturn(true);
        when(resourceService.listForCourse(3L, student, query, null, null))
                .thenReturn(PageResponse.of(List.of(resource("application/pdf", "published")), 4, query));

        mvc.perform(get("/api/v1/courses/3/resources")
                        .param("page", "1")
                        .param("size", "2")
                        .with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(4))
                .andExpect(jsonPath("$.page").value(1))
                .andExpect(jsonPath("$.size").value(2))
                .andExpect(jsonPath("$.items[0].title").value("第一讲 线性规划"));
    }

    @Test
    void resourceFiltersAreForwarded() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        PageQuery query = new PageQuery(true, 0, 10);
        when(courseAuthorization.canReadCourse(any(), eq(3L))).thenReturn(true);
        when(resourceService.listForCourse(3L, student, query, "讲义", "published"))
                .thenReturn(PageResponse.of(List.of(), 0, query));

        mvc.perform(get("/api/v1/courses/3/resources")
                        .param("page", "0")
                        .param("size", "10")
                        .param("q", "讲义")
                        .param("status", "published")
                        .with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(0));
    }

    @Test
    void sizeOnlyOnResourceListEntersPagedMode() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        PageQuery query = new PageQuery(true, 0, 10);
        when(courseAuthorization.canReadCourse(any(), eq(3L))).thenReturn(true);
        when(resourceService.listForCourse(3L, student, query, null, null))
                .thenReturn(PageResponse.of(List.of(), 0, query));

        mvc.perform(get("/api/v1/courses/3/resources").param("size", "10").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.page").value(0))
                .andExpect(jsonPath("$.size").value(10))
                .andExpect(jsonPath("$.items").isArray());
    }

    @Test
    void invalidResourcePaginationIsRejected() throws Exception {
        when(courseAuthorization.canReadCourse(any(), eq(3L))).thenReturn(true);

        mvc.perform(get("/api/v1/courses/3/resources")
                        .param("page", "abc")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.page").exists());

        verify(resourceService, never()).listForCourse(anyLong(), any(), any(), any(), any());
    }

    @Test
    void previewRequiresAuthentication() throws Exception {
        mvc.perform(get("/api/v1/resources/5/preview"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_REQUIRED"));
    }

    @Test
    void previewServesPdfInline() throws Exception {
        Path file = uploadDirectory.resolve("lecture.pdf");
        Files.writeString(file, "%PDF-1.4 test", StandardCharsets.US_ASCII);
        when(resourceAuthorization.canRead(any(), eq(5L))).thenReturn(true);
        when(resourceService.get(5L)).thenReturn(resource("application/pdf", "published"));
        when(resourceService.file(5L)).thenReturn(file);

        mvc.perform(get("/api/v1/resources/5/preview")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isOk())
                .andExpect(header().string("Content-Type", "application/pdf"))
                .andExpect(header().string("Content-Disposition", org.hamcrest.Matchers.startsWith("inline")))
                .andExpect(header().string("X-Content-Type-Options", "nosniff"));
    }

    @Test
    void previewRejectsFormatsBrowsersCannotRender() throws Exception {
        when(resourceAuthorization.canRead(any(), eq(5L))).thenReturn(true);
        when(resourceService.get(5L)).thenReturn(resource(
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "published"));

        mvc.perform(get("/api/v1/resources/5/preview")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isUnsupportedMediaType())
                .andExpect(jsonPath("$.message").value("该格式不支持在线预览，请下载后查看。"));
    }

    @Test
    void textPreviewRequiresAuthentication() throws Exception {
        mvc.perform(get("/api/v1/resources/5/text"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_REQUIRED"));
    }

    @Test
    void textPreviewDeniedWhenCannotReadResource() throws Exception {
        mvc.perform(get("/api/v1/resources/5/text")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isForbidden());
        verify(resourceService, never()).previewText(anyLong());
    }

    @Test
    void textPreviewReturnsParsedChunks() throws Exception {
        when(resourceAuthorization.canRead(any(), eq(5L))).thenReturn(true);
        when(resourceService.previewText(5L)).thenReturn(new ResourceService.TextPreviewView(
                5L, "第一讲 线性规划", "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                List.of(new ResourceService.TextChunkView("paragraph", "1", "目标函数与约束条件"))));

        mvc.perform(get("/api/v1/resources/5/text")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(5))
                .andExpect(jsonPath("$.chunks[0].locatorType").value("paragraph"))
                .andExpect(jsonPath("$.chunks[0].text").value("目标函数与约束条件"));
    }

    @Test
    void downloadKeepsAttachmentDisposition() throws Exception {
        Path file = uploadDirectory.resolve("lecture.pdf");
        Files.writeString(file, "%PDF-1.4 test", StandardCharsets.US_ASCII);
        when(resourceAuthorization.canRead(any(), eq(5L))).thenReturn(true);
        when(resourceService.get(5L)).thenReturn(resource("application/pdf", "published"));
        when(resourceService.file(5L)).thenReturn(file);

        mvc.perform(get("/api/v1/resources/5/download")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isOk())
                .andExpect(header().string("Content-Disposition", org.hamcrest.Matchers.startsWith("attachment")));
    }

    @Test
    void studentCannotPublish() throws Exception {
        when(resourceAuthorization.courseId(5L)).thenReturn(3L);
        when(courseAuthorization.canManageCourse(any(), eq(3L))).thenReturn(false);

        mvc.perform(post("/api/v1/resources/5/publish")
                        .with(user(TestPrincipals.of(7, "student01", "student")))
                        .with(csrf()))
                .andExpect(status().isForbidden());

        verify(resourceService, never()).publish(anyLong(), any());
    }

    @Test
    void teacherPublishesWithinOwnCourse() throws Exception {
        MathHubUserPrincipal teacher = TestPrincipals.of(2, "teacher01", "teacher");
        when(resourceAuthorization.courseId(5L)).thenReturn(3L);
        when(courseAuthorization.canManageCourse(any(), eq(3L))).thenReturn(true);
        when(resourceService.publish(5L, teacher)).thenReturn(resource("application/pdf", "published"));

        mvc.perform(post("/api/v1/resources/5/publish").with(user(teacher)).with(csrf()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("published"));
    }

    @Test
    void uploadWithoutCsrfTokenIsRejected() throws Exception {
        MockMultipartFile file = new MockMultipartFile("file", "lecture.pdf", "application/pdf", "pdf".getBytes());

        mvc.perform(multipart("/api/v1/courses/3/resources")
                        .file(file)
                        .param("title", "第一讲")
                        .with(user(TestPrincipals.of(2, "teacher01", "teacher"))))
                .andExpect(status().isForbidden());
    }

    @Test
    void teacherUploadsResource() throws Exception {
        MathHubUserPrincipal teacher = TestPrincipals.of(2, "teacher01", "teacher");
        MockMultipartFile file = new MockMultipartFile("file", "lecture.pdf", "application/pdf", "pdf".getBytes());
        when(courseAuthorization.canManageCourse(any(), eq(3L))).thenReturn(true);
        when(resourceService.upload(eq(3L), eq("第一讲"), eq("course"), any(), eq(teacher)))
                .thenReturn(resource("application/pdf", "draft"));

        mvc.perform(multipart("/api/v1/courses/3/resources")
                        .file(file)
                        .param("title", "第一讲")
                        .with(user(teacher))
                        .with(csrf()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("draft"))
                .andExpect(jsonPath("$.title").value("第一讲 线性规划"));
    }
}
