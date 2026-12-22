package org.mathhub.resources;

import java.io.IOException;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import java.util.Map;
import org.mathhub.ai.AiInternalClient;
import org.mathhub.api.LikePatterns;
import org.mathhub.api.PageQuery;
import org.mathhub.api.PageResponse;
import org.mathhub.auth.MathHubUserPrincipal;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.dao.EmptyResultDataAccessException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import static org.springframework.http.HttpStatus.*;

@Service
public class ResourceService {
    private static final List<String> PUBLISHABLE_STATUSES = List.of("ready", "withdrawn", "failed");
    private final JdbcTemplate jdbc;
    private final LocalFileStorage storage;
    private final AiInternalClient ai;
    private final long maxBytes;
    public ResourceService(JdbcTemplate jdbc, LocalFileStorage storage, AiInternalClient ai, @Value("${mathhub.storage.max-file-bytes:52428800}") long maxBytes) {
        this.jdbc = jdbc; this.storage = storage; this.ai=ai; this.maxBytes = maxBytes;
    }

    @Transactional
    public ResourceView upload(long courseId, String title, String visibility, MultipartFile file, MathHubUserPrincipal user) {
        if (file == null || file.isEmpty()) throw new ResponseStatusException(BAD_REQUEST, "请选择一个文件。");
        if (file.getSize() > maxBytes) throw new ResponseStatusException(PAYLOAD_TOO_LARGE, "文件超过上传大小限制。");
        if (title == null || title.isBlank() || title.length() > 240) throw new ResponseStatusException(BAD_REQUEST, "标题必填且不能超过 240 个字符。");
        if (!List.of("course", "public").contains(visibility)) throw new ResponseStatusException(BAD_REQUEST, "可见范围无效。");
        String extension = extension(file.getOriginalFilename());
        String mime = switch (extension) { case "pdf" -> "application/pdf"; case "pptx" -> "application/vnd.openxmlformats-officedocument.presentationml.presentation"; case "docx" -> "application/vnd.openxmlformats-officedocument.wordprocessingml.document"; default -> throw new ResponseStatusException(UNSUPPORTED_MEDIA_TYPE, "仅支持 PDF、PPTX 与 DOCX 文件。"); };
        validateSignature(file, extension);
        String key;
        try { key = storage.store(file, extension); }
        catch (IOException e) { throw new ResponseStatusException(INTERNAL_SERVER_ERROR, "文件保存失败。"); }
        try {
            String checksum = sha256(storage.resolve(key));
            jdbc.update("INSERT INTO resources(course_id,uploader_id,title,resource_type,storage_key,mime_type,size_bytes,visibility,status,checksum) VALUES(?,?,?,?,?,?,?,?, 'ready',?)",
                    courseId, user.getId(), title.strip(), extension, key, mime, file.getSize(), visibility, checksum);
            Long id = jdbc.queryForObject("SELECT id FROM resources WHERE storage_key=?", Long.class, key);
            audit(user.getId(), "resource.uploaded", id);
            return get(id);
        } catch (IOException e) { storage.deleteQuietly(key); throw new ResponseStatusException(INTERNAL_SERVER_ERROR, "文件校验失败。"); }
        catch (RuntimeException e) { storage.deleteQuietly(key); throw e; }
    }

    public PageResponse<ResourceView> listForCourse(long courseId, MathHubUserPrincipal user, PageQuery query,
                                                    String keyword, String status) {
        boolean admin = user.getRoleCodes().contains("admin");
        StringBuilder where = new StringBuilder("""
                FROM resources r JOIN courses c ON c.id=r.course_id
                WHERE r.course_id=? AND (r.status='published' OR r.uploader_id=? OR c.owner_id=? OR ?=1)
                """);
        List<Object> arguments = new java.util.ArrayList<>(List.of(courseId, user.getId(), user.getId(), admin ? 1 : 0));
        if (keyword != null && !keyword.isBlank()) {
            where.append(" AND r.title LIKE ?");
            arguments.add(LikePatterns.contains(keyword));
        }
        if (status != null && !status.isBlank()) {
            where.append(" AND r.status = ?");
            arguments.add(status.strip());
        }
        if (!query.paged()) {
            List<ResourceView> items = jdbc.query("""
                    SELECT r.id,r.course_id,r.uploader_id,r.title,r.resource_type,r.mime_type,r.size_bytes,r.visibility,r.status,r.checksum,r.created_at
                    """ + where + " ORDER BY r.created_at DESC, r.id DESC",
                    (r,n)->map(r), arguments.toArray());
            return PageResponse.legacy(items);
        }
        Long total = jdbc.queryForObject("SELECT COUNT(*) " + where, Long.class, arguments.toArray());
        List<Object> pageArguments = new java.util.ArrayList<>(arguments);
        pageArguments.add(query.size());
        pageArguments.add(query.offset());
        List<ResourceView> items = jdbc.query("""
                SELECT r.id,r.course_id,r.uploader_id,r.title,r.resource_type,r.mime_type,r.size_bytes,r.visibility,r.status,r.checksum,r.created_at
                """ + where + " ORDER BY r.created_at DESC, r.id DESC LIMIT ? OFFSET ?",
                (r,n)->map(r), pageArguments.toArray());
        return PageResponse.of(items, total == null ? 0 : total, query);
    }
    public ResourceView get(long id) {
        try { return jdbc.queryForObject("SELECT id,course_id,uploader_id,title,resource_type,mime_type,size_bytes,visibility,status,checksum,created_at FROM resources WHERE id=?", (r,n)->map(r), id); }
        catch (EmptyResultDataAccessException e) { throw new ResponseStatusException(NOT_FOUND, "资源不存在。"); }
    }
    public TextPreviewView previewText(long id) {
        ResourceView resource = get(id);
        List<TextChunkView> chunks = jdbc.query("""
                SELECT locator_type, locator_value, text_content
                FROM resource_chunks WHERE resource_id=? ORDER BY id
                """, (r, n) -> new TextChunkView(r.getString("locator_type"), r.getString("locator_value"), r.getString("text_content")), id);
        if (chunks.isEmpty()) throw new ResponseStatusException(NOT_FOUND, "资料还没有可预览的文本，请下载原文件或稍后重试。");
        return new TextPreviewView(resource.id(), resource.title(), resource.mimeType(), chunks);
    }

    public Path file(long id) {
        ResourceView resource = get(id);
        try { return storage.resolve(jdbc.queryForObject("SELECT storage_key FROM resources WHERE id=?", String.class, id)); }
        catch (IOException e) { throw new ResponseStatusException(NOT_FOUND, "文件不存在。"); }
    }

    /**
     * Publishes a resource: parse -> index -> persist chunks. Any failure marks the resource and the
     * ingestion job as failed instead of leaving a broken resource in the ready state.
     */
    @Transactional(noRollbackFor = ResponseStatusException.class)
    public ResourceView publish(long id, MathHubUserPrincipal user) {
        ResourceView resource = get(id);
        if (!PUBLISHABLE_STATUSES.contains(resource.status())) throw new ResponseStatusException(CONFLICT, "当前状态不能发布。");
        return runPublish(resource, user);
    }

    /**
     * Retries an ingestion that previously failed. The resource is reset to ready and the same
     * publish pipeline runs again; a second failure is recorded on the latest ingestion job.
     */
    @Transactional(noRollbackFor = ResponseStatusException.class)
    public ResourceView retry(long id, MathHubUserPrincipal user) {
        ResourceView resource = get(id);
        if (!"failed".equals(resource.status())) throw new ResponseStatusException(CONFLICT, "只有解析失败的资源可以重试。");
        jdbc.update("UPDATE resources SET status='ready' WHERE id=?", id);
        audit(user.getId(), "resource.retry", id);
        return runPublish(resource, user);
    }

    private ResourceView runPublish(ResourceView resource, MathHubUserPrincipal user) {
        long id = resource.id();
        startIngestion(id);
        Path path;
        try {
            path = file(id);
        } catch (RuntimeException storageFailure) {
            throw failure(id, "STORAGE_FAILED", "读取资源文件失败，已标记为失败，可稍后重试。", storageFailure);
        }
        Map<?, ?> parsed;
        try {
            parsed = ai.parse(id, path, path.getFileName().toString());
        } catch (IOException | RuntimeException parseFailure) {
            throw failure(id, "PARSE_FAILED", "文档解析失败，已标记为失败，可稍后重试。", parseFailure);
        }
        Object value = parsed == null ? null : parsed.get("chunks");
        if (!(value instanceof List<?> chunks) || chunks.isEmpty()) {
            markFailed(id, "PARSE_FAILED");
            throw new ResponseStatusException(CONFLICT, "文档未提取到可检索文本。");
        }
        try {
            ai.index(chunks);
        } catch (RuntimeException indexFailure) {
            throw failure(id, "INDEX_FAILED", "文档索引失败，已标记为失败，可稍后重试。", indexFailure);
        }
        jdbc.update("DELETE FROM resource_chunks WHERE resource_id=?", id);
        for (int i = 0; i < chunks.size(); i++) {
            if (!(chunks.get(i) instanceof Map<?, ?> chunk)) continue;
            jdbc.update("INSERT INTO resource_chunks(resource_id,chunk_no,text_content,locator_type,locator_value,content_hash) VALUES(?,?,?,?,?,?)",
                    id, i, String.valueOf(chunk.get("text")), String.valueOf(chunk.get("locator_type")), String.valueOf(chunk.get("locator_value")), String.valueOf(chunk.get("content_hash")));
        }
        finishIngestion(id, "succeeded", null);
        jdbc.update("UPDATE resources SET status='published' WHERE id=?", id);
        audit(user.getId(), "resource.published", id);
        return get(id);
    }

    @Transactional public ResourceView withdraw(long id, MathHubUserPrincipal user) {
        ResourceView resource = get(id);
        if (!"published".equals(resource.status())) throw new ResponseStatusException(CONFLICT, "只有已发布资源可以撤回。");
        ai.deleteResource(id);
        jdbc.update("UPDATE resources SET status='withdrawn' WHERE id=?", id);
        audit(user.getId(), "resource.withdrawn", id);
        return get(id);
    }

    /** Latest ingestion job for a resource, used by the teacher resource console to explain failures. */
    public IngestionJobView latestIngestion(long resourceId) {
        List<IngestionJobView> jobs = jdbc.query("""
                SELECT resource_id,status,attempts,error_code,started_at,finished_at
                FROM ingestion_jobs WHERE resource_id=? ORDER BY id DESC LIMIT 1""",
                (r,n)->new IngestionJobView(r.getLong("resource_id"), r.getString("status"), r.getInt("attempts"),
                        r.getString("error_code"), timestamp(r,"started_at"), timestamp(r,"finished_at")), resourceId);
        if (jobs.isEmpty()) throw new ResponseStatusException(NOT_FOUND, "该资源尚未产生解析任务。");
        return jobs.get(0);
    }

    private void startIngestion(long resourceId) {
        int updated = jdbc.update("UPDATE ingestion_jobs SET status='running', attempts=attempts+1, error_code=NULL, started_at=UTC_TIMESTAMP(), finished_at=NULL WHERE resource_id=?", resourceId);
        if (updated == 0) {
            jdbc.update("INSERT INTO ingestion_jobs(resource_id,status,attempts,started_at) VALUES(?,'running',1,UTC_TIMESTAMP())", resourceId);
        }
    }
    private void finishIngestion(long resourceId, String status, String errorCode) {
        jdbc.update("UPDATE ingestion_jobs SET status=?, error_code=?, finished_at=UTC_TIMESTAMP() WHERE resource_id=?", status, errorCode, resourceId);
    }
    private void markFailed(long resourceId, String errorCode) {
        jdbc.update("UPDATE resources SET status='failed' WHERE id=?", resourceId);
        finishIngestion(resourceId, "failed", errorCode);
    }
    private ResponseStatusException failure(long resourceId, String errorCode, String message, Throwable cause) {
        markFailed(resourceId, errorCode);
        return new ResponseStatusException(INTERNAL_SERVER_ERROR, message, cause);
    }
    private void audit(long actor,String action,long id) { jdbc.update("INSERT INTO audit_logs(actor_id,action,target_type,target_id,trace_id) VALUES(?,?,'resource',?,?)",actor,action,id,UUID.randomUUID().toString()); }
    private String extension(String name) { if (name==null || !name.contains(".")) throw new ResponseStatusException(UNSUPPORTED_MEDIA_TYPE,"文件类型不支持。"); return name.substring(name.lastIndexOf('.')+1).toLowerCase(java.util.Locale.ROOT); }
    private void validateSignature(MultipartFile file, String extension) {
        try (var input=file.getInputStream()) {
            if (extension.equals("pdf")) {
                byte[] header=input.readNBytes(5);
                if (!java.util.Arrays.equals(header, "%PDF-".getBytes(java.nio.charset.StandardCharsets.US_ASCII))) throw new ResponseStatusException(UNSUPPORTED_MEDIA_TYPE,"文件内容与 PDF 扩展名不匹配。");
                return;
            }
            boolean types=false,main=false;
            try (var zip=new java.util.zip.ZipInputStream(input)) {
                java.util.zip.ZipEntry entry;
                while ((entry=zip.getNextEntry())!=null) {
                    if (entry.getName().equals("[Content_Types].xml")) types=true;
                    if (extension.equals("docx") && entry.getName().equals("word/document.xml")) main=true;
                    if (extension.equals("pptx") && entry.getName().equals("ppt/presentation.xml")) main=true;
                }
            }
            if (!types || !main) throw new ResponseStatusException(UNSUPPORTED_MEDIA_TYPE,"文件内容与 Office 文档扩展名不匹配。");
        } catch (IOException e) { throw new ResponseStatusException(BAD_REQUEST,"无法读取上传文件。"); }
    }
    private String sha256(Path path) throws IOException { try { return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(java.nio.file.Files.readAllBytes(path))); } catch(NoSuchAlgorithmException e){throw new IllegalStateException(e);} }
    private String timestamp(java.sql.ResultSet result, String column) throws SQLException {
        Timestamp value = result.getTimestamp(column);
        return value == null ? null : value.toInstant().toString();
    }
    private ResourceView map(java.sql.ResultSet r) throws java.sql.SQLException { return new ResourceView(r.getLong("id"),r.getLong("course_id"),r.getLong("uploader_id"),r.getString("title"),r.getString("resource_type"),r.getString("mime_type"),r.getLong("size_bytes"),r.getString("visibility"),r.getString("status"),r.getString("checksum"),r.getTimestamp("created_at").toInstant().toString()); }
    public record ResourceView(long id,long courseId,long uploaderId,String title,String resourceType,String mimeType,long sizeBytes,String visibility,String status,String checksum,String createdAt) {}
    public record TextChunkView(String locatorType,String locatorValue,String text){}
    public record TextPreviewView(long id,String title,String mimeType,List<TextChunkView> chunks){}
    public record IngestionJobView(long resourceId,String status,int attempts,String errorCode,String startedAt,String finishedAt) {}
}