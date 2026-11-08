package org.mathhub.chat;

import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.util.List;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.api.PaginationMetrics;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/chat")
public class ChatController {
    private final ChatService service;
    private final PaginationMetrics paginationMetrics;
    public ChatController(ChatService service, PaginationMetrics paginationMetrics){
        this.service=service;
        this.paginationMetrics=paginationMetrics;
    }

    @PostMapping("/sessions")
    public ChatService.SessionView create(@RequestBody(required=false) CreateSession request,Authentication auth){
        return service.create(user(auth),request==null?null:request.title());
    }
    @GetMapping("/sessions")
    public Object list(
            @RequestParam(required=false) String page,
            @RequestParam(required=false) String size,
            Authentication auth){
        PageQuery query=PageQuery.parse(page,size);
        if(!query.paged()) paginationMetrics.recordLegacy("GET /api/v1/chat/sessions");
        PageResponse<ChatService.SessionView> response=service.list(user(auth),query);
        return response.unwrap(query);
    }
    @GetMapping("/sessions/{id}")
    public ChatService.ConversationView get(@PathVariable long id,Authentication auth){return service.get(id,user(auth));}
    @DeleteMapping("/sessions/{id}")
    @ResponseStatus(org.springframework.http.HttpStatus.NO_CONTENT)
    public void delete(@PathVariable long id,Authentication auth){service.delete(id,user(auth));}
    @PostMapping("/sessions/{id}/messages")
    public ChatService.AnswerView ask(@PathVariable long id,@Valid @RequestBody AskRequest request,Authentication auth){return service.ask(id,request.content(),user(auth));}
    @PostMapping("/messages/{id}/feedback")
    public void feedback(@PathVariable long id,@Valid @RequestBody FeedbackRequest request,Authentication auth){service.feedback(id,request.rating(),request.comment(),user(auth));}
    private MathHubUserPrincipal user(Authentication auth){return (MathHubUserPrincipal)auth.getPrincipal();}
    public record CreateSession(@Size(max=240) String title){}
    public record AskRequest(@NotBlank @Size(max=4000) String content){}
    public record FeedbackRequest(@jakarta.validation.constraints.Min(-1) @jakarta.validation.constraints.Max(1) int rating,@Size(max=1000) String comment){}
}
