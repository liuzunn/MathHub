package org.mathhub.courses;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.util.List;
import org.mathhub.api.ApiExceptionHandler;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.api.PaginationMetrics;
import org.mathhub.auth.JdbcUserDetailsService;
import org.mathhub.auth.MathHubUserPrincipal;
import org.mathhub.auth.SecurityConfig;
import org.mathhub.web.TestPrincipals;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(CourseController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class CourseControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private CourseService courseService;

    @MockitoBean
    private CourseMemberService courseMemberService;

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

    @Test
    void anonymousCannotListCourses() throws Exception {
        mvc.perform(get("/api/v1/courses"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_REQUIRED"));
    }

    @Test
    void studentReceivesOnlyTheirOwnCourseList() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(courseService.listCourses(eq(student), eq(PageQuery.legacy()), isNull(), isNull())).thenReturn(
                PageResponse.legacy(List.of(
                        new CourseService.CourseView(4L, "MATH101", "数学建模方法与实践", "课程简介", 2L, "published"))));

        mvc.perform(get("/api/v1/courses").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].code").value("MATH101"))
                .andExpect(jsonPath("$[0].ownerId").value(2));

        verify(courseService).listCourses(eq(student), eq(PageQuery.legacy()), isNull(), isNull());
    }

    @Test
    void pagedCourseListReturnsEnvelope() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        PageQuery query = new PageQuery(true, 0, 20);
        when(courseService.listCourses(student, query, null, null)).thenReturn(PageResponse.of(List.of(
                new CourseService.CourseView(4L, "MATH101", "数学建模方法与实践", "课程简介", 2L, "published")),
                3, query));

        mvc.perform(get("/api/v1/courses").param("page", "0").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(3))
                .andExpect(jsonPath("$.page").value(0))
                .andExpect(jsonPath("$.size").value(20))
                .andExpect(jsonPath("$.items[0].code").value("MATH101"));
    }

    @Test
    void courseFiltersAreForwarded() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        PageQuery query = new PageQuery(true, 0, 10);
        when(courseService.listCourses(student, query, "MATH", "published"))
                .thenReturn(PageResponse.of(List.of(), 0, query));

        mvc.perform(get("/api/v1/courses")
                        .param("page", "0")
                        .param("size", "10")
                        .param("q", "MATH")
                        .param("status", "published")
                        .with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(0));
    }

    @Test
    void sizeOnlyEntersPagedModeWithFirstPage() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        PageQuery query = new PageQuery(true, 0, 10);
        when(courseService.listCourses(student, query, null, null)).thenReturn(PageResponse.of(List.of(), 0, query));

        mvc.perform(get("/api/v1/courses").param("size", "10").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.page").value(0))
                .andExpect(jsonPath("$.size").value(10))
                .andExpect(jsonPath("$.items").isArray());
    }

    @Test
    void emptyPageBeyondLastKeepsTotal() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        PageQuery query = new PageQuery(true, 3, 2);
        when(courseService.listCourses(student, query, null, null)).thenReturn(PageResponse.of(List.of(), 5, query));

        mvc.perform(get("/api/v1/courses").param("page", "3").param("size", "2").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(5))
                .andExpect(jsonPath("$.items").isEmpty());
    }

    @Test
    void invalidPageIsRejectedBeforeCallingTheService() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");

        mvc.perform(get("/api/v1/courses").param("page", "-1").with(user(student)))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.page").exists());

        verify(courseService, never()).listCourses(any(), any(), any(), any());
    }

    @Test
    void nonNumericPageReturnsValidationError() throws Exception {
        mvc.perform(get("/api/v1/courses")
                        .param("page", "abc")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.page").exists());
    }

    @Test
    void oversizedSizeReturnsValidationError() throws Exception {
        mvc.perform(get("/api/v1/courses")
                        .param("size", "101")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.size").exists());
    }

    @Test
    void multipleInvalidPageParametersListEveryField() throws Exception {
        mvc.perform(get("/api/v1/courses")
                        .param("page", "abc")
                        .param("size", "101")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.page").exists())
                .andExpect(jsonPath("$.details.size").exists());
    }

    @Test
    void blankPageParameterReturnsValidationError() throws Exception {
        mvc.perform(get("/api/v1/courses")
                        .param("page", "")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.page").exists());
    }

    @Test
    void studentCannotCreateCourse() throws Exception {
        mvc.perform(post("/api/v1/courses")
                        .with(user(TestPrincipals.of(7, "student01", "student")))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"code":"MATH102","title":"新建课程"}
                                """))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("ACCESS_DENIED"));

        verify(courseService, never()).createCourse(any(), any());
    }

    @Test
    void teacherCreatesCourse() throws Exception {
        MathHubUserPrincipal teacher = TestPrincipals.of(2, "teacher01", "teacher");
        when(courseService.createCourse(any(), eq(teacher))).thenReturn(
                new CourseService.CourseView(11L, "MATH102", "新建课程", null, 2L, "draft"));

        mvc.perform(post("/api/v1/courses")
                        .with(user(teacher))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"code":"MATH102","title":"新建课程"}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(11))
                .andExpect(jsonPath("$.status").value("draft"));
    }

    @Test
    void courseDetailRejectsStudentOutsideTheCourse() throws Exception {
        when(courseAuthorization.canReadCourse(any(), eq(9L))).thenReturn(false);

        mvc.perform(get("/api/v1/courses/9").with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("ACCESS_DENIED"));

        verify(courseService, never()).getCourse(9L);
    }

    @Test
    void courseDetailIsServedToAuthorizedMember() throws Exception {
        when(courseAuthorization.canReadCourse(any(), eq(9L))).thenReturn(true);
        when(courseService.getCourse(9L)).thenReturn(
                new CourseService.CourseView(9L, "MATH201", "概率论", null, 2L, "published"));

        mvc.perform(get("/api/v1/courses/9").with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.title").value("概率论"));
    }

    @Test
    void membersAreOnlyVisibleToCourseManagers() throws Exception {
        when(courseAuthorization.canManageCourse(any(), eq(9L))).thenReturn(false);

        mvc.perform(get("/api/v1/courses/9/members").with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isForbidden());

        verify(courseMemberService, never()).listMembers(9L);
    }
}