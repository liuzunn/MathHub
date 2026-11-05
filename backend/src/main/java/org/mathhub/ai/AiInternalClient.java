package org.mathhub.ai;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestClient;
import org.springframework.http.client.MultipartBodyBuilder;

@Component
public class AiInternalClient {
    private final RestClient client;
    private final String key;
    public AiInternalClient(RestClient.Builder builder,
            @Value("${mathhub.ai.base-url:http://localhost:8000}") String baseUrl,
            @Value("${mathhub.ai.internal-key:}") String key) {
        this.client=builder.baseUrl(baseUrl).build(); this.key=key;
    }
    public Map<?,?> parse(long resourceId,Path path,String filename) throws IOException {
        byte[] data=Files.readAllBytes(path);
        MultipartBodyBuilder body=new MultipartBodyBuilder();
        body.part("file",new ByteArrayResource(data){@Override public String getFilename(){return filename;}})
                .contentType(MediaType.APPLICATION_OCTET_STREAM);
        return client.post().uri("/internal/parse?resource_id={id}",resourceId)
                .header("X-MathHub-Internal-Key",key).contentType(MediaType.MULTIPART_FORM_DATA)
                .body(body.build()).retrieve().body(Map.class);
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
