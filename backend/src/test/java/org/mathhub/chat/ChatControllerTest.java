package org.mathhub.chat;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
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

@WebMvcTest(ChatController.class)
@Import({SecurityConfig.class, ApiExceptionHandler.class})
class ChatControllerTest {

    @Autowired
    private MockMvc mvc;

    @MockitoBean
    private ChatService chatService;

    @MockitoBean
    private JdbcUserDetailsService jdbcUserDetailsService;

    @MockitoBean
    private PaginationMetrics paginationMetrics;

    @BeforeEach
    void makeSessionRefreshTransparent() {
        TestPrincipals.stubSessionRefresh(jdbcUserDetailsService);
    }

    @Test
    void anonymousCannotReadSessions() throws Exception {
        mvc.perform(get("/api/v1/chat/sessions"))
                .andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("AUTHENTICATION_REQUIRED"));
    }

    @Test
    void legacySessionListStaysAnArray() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(chatService.list(student, PageQuery.legacy())).thenReturn(PageResponse.legacy(List.of(
                new ChatService.SessionView(12L, "新对话", "2026-11-07T10:00:00Z"))));

        mvc.perform(get("/api/v1/chat/sessions").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].id").value(12));
    }

    @Test
    void pagedSessionListReturnsEnvelope() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        PageQuery query = new PageQuery(true, 0, 5);
        when(chatService.list(student, query)).thenReturn(PageResponse.of(List.of(
                new ChatService.SessionView(12L, "新对话", "2026-11-07T10:00:00Z")), 8, query));

        mvc.perform(get("/api/v1/chat/sessions").param("size", "5").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.total").value(8))
                .andExpect(jsonPath("$.size").value(5))
                .andExpect(jsonPath("$.items[0].id").value(12));
    }

    @Test
    void invalidSessionPageIsRejected() throws Exception {
        mvc.perform(get("/api/v1/chat/sessions").param("page", "-1")
                        .with(user(TestPrincipals.of(7, "student01", "student"))))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.page").exists());
    }

    @Test
    void studentCreatesSession() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(chatService.create(eq(student), eq("新对话"))).thenReturn(
                new ChatService.SessionView(12L, "新对话", "2026-11-07T10:00:00Z"));

        mvc.perform(post("/api/v1/chat/sessions")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"title":"新对话"}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.id").value(12))
                .andExpect(jsonPath("$.title").value("新对话"));
    }

    @Test
    void blankQuestionIsRejectedBeforeHitTheService() throws Exception {
        mvc.perform(post("/api/v1/chat/sessions/12/messages")
                        .with(user(TestPrincipals.of(7, "student01", "student")))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"content":"   "}
                                """))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.details.content").exists());

        verify(chatService, org.mockito.Mockito.never()).ask(any(Long.class), any(), any());
    }

    @Test
    void answerCarriesCitationsAndRefusalFlag() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(chatService.ask(eq(12L), eq("线性规划的标准形式是什么？"), eq(student))).thenReturn(
                new ChatService.AnswerView(30L, 31L, "标准形式要求目标函数最大化……", List.of(
                        new ChatService.CitationView(1, 5L, "第一讲 线性规划", "page", "3", "目标函数与约束条件的标准形式")), false));

        mvc.perform(post("/api/v1/chat/sessions/12/messages")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"content":"线性规划的标准形式是什么？"}
                                """))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.refused").value(false))
                .andExpect(jsonPath("$.citations[0].resourceId").value(5))
                .andExpect(jsonPath("$.citations[0].locatorValue").value("3"));
    }

    @Test
    void feedbackRatingIsValidated() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");

        mvc.perform(post("/api/v1/chat/messages/31/feedback")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"rating":5}
                                """))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.details.rating").exists());

        mvc.perform(post("/api/v1/chat/messages/31/feedback")
                        .with(user(student))
                        .with(csrf())
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"rating":1}
                                """))
                .andExpect(status().isOk());

        verify(chatService).feedback(31L, 1, null, student);
    }

    @Test
    void studentDeletesOwnSession() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");

        mvc.perform(delete("/api/v1/chat/sessions/12").with(user(student)).with(csrf()))
                .andExpect(status().isNoContent());

        verify(chatService).delete(12L, student);
    }

    @Test
    void conversationReturnsStoredMessages() throws Exception {
        MathHubUserPrincipal student = TestPrincipals.of(7, "student01", "student");
        when(chatService.get(12L, student)).thenReturn(new ChatService.ConversationView(
                new ChatService.SessionView(12L, "线性规划", "2026-11-07T10:00:00Z"),
                List.of(new ChatService.MessageView(30L, "user", "问题", "2026-11-07T10:00:05Z", List.of()))));

        mvc.perform(get("/api/v1/chat/sessions/12").with(user(student)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.session.id").value(12))
                .andExpect(jsonPath("$.messages[0].role").value("user"));
    }
}
