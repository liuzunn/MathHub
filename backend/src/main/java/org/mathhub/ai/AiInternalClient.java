package org.mathhub.ai;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.RestClient;

@Component
public class AiInternalClient {
    private final RestClient client;
    private final String key;
    public AiInternalClient(RestClient.Builder builder,
            @Value("${mathhub.ai.base-url:http://localhost:8000}") String baseUrl,
            @Value("${mathhub.ai.internal-key:}") String key) {
        this.client=builder.baseUrl(baseUrl).build(); this.key=key;
    }
    /**
     * Sends the multipart body by hand instead of using MultipartBodyBuilder: that builder drags
     * Spring's reactive codecs into the request, which are not on the servlet classpath
     * (java.lang.NoClassDefFoundError: org/reactivestreams/Publisher).
     */
    public Map<?,?> parse(long resourceId,Path path,String filename) throws IOException {
        byte[] data=Files.readAllBytes(path);
        String safeName=filename.replace("\"","").replace("\r","").replace("\n","");
        String boundary="----MathHub"+UUID.randomUUID().toString().replace("-","");
        byte[] head=("--"+boundary+"\r\n"
                +"Content-Disposition: form-data; name=\"file\"; filename=\""+safeName+"\"\r\n"
                +"Content-Type: application/octet-stream\r\n\r\n").getBytes(StandardCharsets.UTF_8);
        byte[] tail=("\r\n--"+boundary+"--\r\n").getBytes(StandardCharsets.UTF_8);
        byte[] multipart=new byte[head.length+data.length+tail.length];
        System.arraycopy(head,0,multipart,0,head.length);
        System.arraycopy(data,0,multipart,head.length,data.length);
        System.arraycopy(tail,0,multipart,head.length+data.length,tail.length);
        MediaType contentType=new MediaType(MediaType.MULTIPART_FORM_DATA, Map.of("boundary",boundary));
        return client.post().uri("/internal/parse?resource_id={id}",resourceId)
                .header("X-MathHub-Internal-Key",key).contentType(contentType)
                .body(multipart).retrieve().body(Map.class);
    }
    public void index(List<?> chunks) {
        client.post().uri("/internal/index").header("X-MathHub-Internal-Key",key)
                .contentType(MediaType.APPLICATION_JSON).body(Map.of("chunks",chunks)).retrieve().toBodilessEntity();
    }
    public Map<?,?> retrieve(String query,List<Long> allowedIds) {
        return client.post().uri("/internal/retrieve").header("X-MathHub-Internal-Key",key)
                .contentType(MediaType.APPLICATION_JSON).body(Map.of("query",query,"allowed_resource_ids",allowedIds,"limit",5))
                .retrieve().body(Map.class);
    }
    public Map<?,?> generate(String question,List<?> contexts) {
        return client.post().uri("/internal/generate").header("X-MathHub-Internal-Key",key)
                .contentType(MediaType.APPLICATION_JSON).body(Map.of("question",question,"contexts",contexts))
                .retrieve().body(Map.class);
    }
    public void deleteResource(long resourceId) {
        client.delete().uri("/internal/resources/{id}",resourceId).header("X-MathHub-Internal-Key",key).retrieve().toBodilessEntity();
    }
}
