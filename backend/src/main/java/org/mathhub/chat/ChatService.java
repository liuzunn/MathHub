package org.mathhub.chat;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import org.mathhub.ai.AiInternalClient;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import static org.springframework.http.HttpStatus.*;

@Service
public class ChatService {
    private final JdbcTemplate jdbc;
    private final AiInternalClient ai;
    public ChatService(JdbcTemplate jdbc,AiInternalClient ai){this.jdbc=jdbc;this.ai=ai;}

    @Transactional
    public SessionView create(MathHubUserPrincipal user,String title){
        String value=(title==null||title.isBlank())?"新对话":title.strip();
        jdbc.update("INSERT INTO chat_sessions(user_id,title) VALUES(?,?)",user.getId(),value.substring(0,Math.min(240,value.length())));
        long id=jdbc.queryForObject("SELECT LAST_INSERT_ID()",Long.class);
        return session(id,user.getId());
    }
    public PageResponse<SessionView> list(MathHubUserPrincipal user, PageQuery query) {
        if (!query.paged()) {
            return PageResponse.legacy(jdbc.query(
                    "SELECT id,user_id,title,created_at FROM chat_sessions WHERE user_id=? ORDER BY created_at DESC, id DESC",
                    (r,n)->new SessionView(r.getLong("id"),r.getString("title"),r.getTimestamp("created_at").toInstant().toString()),
                    user.getId()));
        }
        Long total = jdbc.queryForObject("SELECT COUNT(*) FROM chat_sessions WHERE user_id=?", Long.class, user.getId());
        List<SessionView> items = jdbc.query(
                "SELECT id,user_id,title,created_at FROM chat_sessions WHERE user_id=? ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (r,n)->new SessionView(r.getLong("id"),r.getString("title"),r.getTimestamp("created_at").toInstant().toString()),
                user.getId(), query.size(), query.offset());
        return PageResponse.of(items, total == null ? 0 : total, query);
    }
    public ConversationView get(long id,MathHubUserPrincipal user){
        SessionView session=session(id,user.getId());
        List<MessageView> messages=jdbc.query("SELECT id,role,content,created_at FROM chat_messages WHERE session_id=? ORDER BY created_at,id",(r,n)->message(r.getLong("id"),r.getString("role"),r.getString("content"),r.getTimestamp("created_at").toInstant().toString()),id);
        return new ConversationView(session,messages);
    }
    @Transactional
    public void delete(long id, MathHubUserPrincipal user) {
        session(id, user.getId());
        jdbc.update("DELETE FROM message_citations WHERE message_id IN (SELECT id FROM chat_messages WHERE session_id = ?)", id);
        jdbc.update("DELETE FROM message_feedback WHERE message_id IN (SELECT id FROM chat_messages WHERE session_id = ?)", id);
        jdbc.update("DELETE FROM chat_messages WHERE session_id = ?", id);
        jdbc.update("DELETE FROM chat_sessions WHERE id = ? AND user_id = ?", id, user.getId());
    }
    @Transactional
    public AnswerView ask(long sessionId,String question,MathHubUserPrincipal user){
        session(sessionId,user.getId());
        String trimmedQuestion=question.strip();
        jdbc.update("INSERT INTO chat_messages(session_id,role,content) VALUES(?,'user',?)",sessionId,trimmedQuestion);
        // Give a freshly created session a meaningful title derived from its first question.
        jdbc.update("UPDATE chat_sessions SET title=? WHERE id=? AND (title IS NULL OR title='新对话')",
                trimmedQuestion.substring(0,Math.min(40,trimmedQuestion.length())),sessionId);
        long userMessage=jdbc.queryForObject("SELECT LAST_INSERT_ID()",Long.class);
        List<Long> allowed=allowedResources(user);
        List<Map<?,?>> hits=new ArrayList<>();
        if(!allowed.isEmpty()){
            Object raw=ai.retrieve(question,allowed).get("hits");
            if(raw instanceof List<?> values) for(Object value:values) if(value instanceof Map<?,?> hit) hits.add(hit);
        }
        List<Map<String,Object>> contexts=new ArrayList<>();
        List<CitationView> citations=new ArrayList<>();
        List<Long> chunkIds=new ArrayList<>();
        for(int i=0;i<Math.min(hits.size(),5);i++){
            Map<?,?> hit=hits.get(i); long resourceId=Long.parseLong(String.valueOf(hit.get("resource_id")));
            String hash=String.valueOf(hit.get("content_hash"));
            Long chunkId=jdbc.query("SELECT id FROM resource_chunks WHERE resource_id=? AND content_hash=?",rs->rs.next()?rs.getLong(1):null,resourceId,hash);
            if(chunkId==null) continue;
            ResourceCitation resource=jdbc.queryForObject("SELECT r.title,rc.locator_type,rc.locator_value FROM resource_chunks rc JOIN resources r ON r.id=rc.resource_id WHERE rc.id=?",(rs,n)->new ResourceCitation(rs.getString("title"),rs.getString("locator_type"),rs.getString("locator_value")),chunkId);
            int ordinal=contexts.size()+1;
            contexts.add(Map.of("text",String.valueOf(hit.get("text")),"citation",ordinal));
            citations.add(new CitationView(ordinal,resourceId,resource.title(),resource.locatorType(),resource.locatorValue(),excerpt(hit.get("text"))));
            chunkIds.add(chunkId);
        }
        Map<?,?> generated=ai.generate(question,contexts);
        String answer=String.valueOf(generated.get("answer"));
        Object modelValue=generated.get("model");
        String model=modelValue==null?"unknown":String.valueOf(modelValue);
        jdbc.update("INSERT INTO chat_messages(session_id,role,content,model_name) VALUES(?,'assistant',?,?)",sessionId,answer,model);
        long answerId=jdbc.queryForObject("SELECT LAST_INSERT_ID()",Long.class);
        for(int i=0;i<citations.size();i++){
            jdbc.update("INSERT INTO message_citations(message_id,chunk_id,ordinal) VALUES(?,?,?)",answerId,chunkIds.get(i),citations.get(i).ordinal());
        }
        return new AnswerView(userMessage,answerId,answer,citations,Boolean.TRUE.equals(generated.get("refused")));
    }
    @Transactional
    public void feedback(long messageId,int rating,String comment,MathHubUserPrincipal user){
        if(rating!=1&&rating!=-1) throw new ResponseStatusException(BAD_REQUEST,"评分只能是 1 或 -1。");
        int owned=jdbc.queryForObject("SELECT COUNT(*) FROM chat_messages m JOIN chat_sessions s ON s.id=m.session_id WHERE m.id=? AND s.user_id=? AND m.role='assistant'",Integer.class,messageId,user.getId());
        if(owned==0) throw new ResponseStatusException(NOT_FOUND,"消息不存在。");
        jdbc.update("INSERT INTO message_feedback(message_id,user_id,rating,comment) VALUES(?,?,?,?) ON DUPLICATE KEY UPDATE rating=VALUES(rating),comment=VALUES(comment)",messageId,user.getId(),rating,comment);
    }
    private List<Long> allowedResources(MathHubUserPrincipal user){
        return jdbc.query("""
                SELECT DISTINCT r.id FROM resources r LEFT JOIN courses c ON c.id=r.course_id
                LEFT JOIN course_members cm ON cm.course_id=r.course_id AND cm.user_id=?
                WHERE r.status='published' AND (r.visibility='public' OR c.owner_id=? OR cm.user_id IS NOT NULL OR ?=1)""",
                (rs,n)->rs.getLong(1),user.getId(),user.getId(),user.getRoleCodes().contains("admin")?1:0);
    }
    private SessionView session(long id,long user){try{return jdbc.queryForObject("SELECT id,title,created_at FROM chat_sessions WHERE id=? AND user_id=?",(r,n)->new SessionView(r.getLong("id"),r.getString("title"),r.getTimestamp("created_at").toInstant().toString()),id,user);}catch(EmptyResultDataAccessException e){throw new ResponseStatusException(NOT_FOUND,"会话不存在。");}}
    private MessageView message(long id,String role,String content,String created){
        List<CitationView> refs=jdbc.query("SELECT mc.ordinal,r.id,r.title,rc.locator_type,rc.locator_value,rc.text_content FROM message_citations mc JOIN resource_chunks rc ON rc.id=mc.chunk_id JOIN resources r ON r.id=rc.resource_id WHERE mc.message_id=? ORDER BY mc.ordinal",(r,n)->new CitationView(r.getInt("ordinal"),r.getLong("id"),r.getString("title"),r.getString("locator_type"),r.getString("locator_value"),excerpt(r.getString("text_content"))),id);
        return new MessageView(id,role,content,created,refs);
    }
    private static String excerpt(Object value){
        String text=value==null?"":String.valueOf(value).strip();
        return text.length()<=400?text:text.substring(0,399)+"…";
    }
    private record ResourceCitation(String title,String locatorType,String locatorValue){}
    public record SessionView(long id,String title,String createdAt){}
    public record MessageView(long id,String role,String content,String createdAt,List<CitationView> citations){}
    public record ConversationView(SessionView session,List<MessageView> messages){}
    public record CitationView(int ordinal,long resourceId,String title,String locatorType,String locatorValue,String excerpt){}
    public record AnswerView(long userMessageId,long assistantMessageId,String answer,List<CitationView> citations,boolean refused){}
}
