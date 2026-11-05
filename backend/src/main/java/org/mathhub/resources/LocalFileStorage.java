package org.mathhub.resources;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

@Component
public class LocalFileStorage {
    private final Path root;
    public LocalFileStorage(@Value("${mathhub.storage.local-path:./var/uploads}") String path) {
        this.root = Path.of(path).toAbsolutePath().normalize();
    }
    public String store(MultipartFile file, String extension) throws IOException {
        Files.createDirectories(root);
        String key = UUID.randomUUID() + "." + extension;
        Path target = root.resolve(key).normalize();
        if (!target.startsWith(root)) throw new IOException("Invalid storage key");
        file.transferTo(target);
        return key;
    }
    public Path resolve(String key) throws IOException {
        Path target = root.resolve(key).normalize();
        if (!target.startsWith(root) || !Files.isRegularFile(target)) throw new IOException("File unavailable");
        return target;
    }
    public void deleteQuietly(String key) {
        try { Files.deleteIfExists(root.resolve(key).normalize()); } catch (IOException ignored) { }
    }
}
