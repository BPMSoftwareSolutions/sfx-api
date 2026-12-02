package sfx.hosted.content;

import static sfx.hosted.content.ContentProjection.at;
import static sfx.hosted.content.ContentProjection.isMatch;
import static sfx.hosted.content.ContentProjection.opt;
import static sfx.hosted.content.ContentProjection.regex;
import static sfx.hosted.content.ContentProjection.text;

import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;
import scenario.kernel.platform.SemanticExecutionGraphScheduler.ExecutionContext;
import sfx.hosted.json.Json;

/**
 * Caller binding and HTTP representations, ported behavior for behavior from
 * {@code providers/hosted/PublicationProjection.cs}. Publication authority and durable transactions belong to the
 * estate's declared publication reader and writer.
 *
 * <p>The .NET primitives (GUID and integer parsing, regular expressions, the {@code JsonNode} indexer) are
 * {@link ContentProjection}'s; see its notes.
 */
public final class PublicationProjection {
    private PublicationProjection() {}

    /** C#'s ArgumentException from {@link #intent}: the write request is refused as CONTENT_WRITE_INVALID. */
    static final class InvalidIntent extends IllegalArgumentException {
        InvalidIntent() {
            super("CONTENT_WRITE_INVALID");
        }
    }

    private static final Pattern DIGEST = regex("^sha256:[a-f0-9]{64}$");
    private static final Pattern PATH = regex("^[a-z0-9][a-z0-9/._-]*$");
    private static final Pattern IDEMPOTENCY_KEY = regex("^[A-Za-z0-9_-]{16,100}$");
    private static final Pattern SITE = regex("^[a-z0-9][a-z0-9-]{0,199}$");
    private static final Pattern PUBLIC_PATH_REFUSED = regex("[\\\\%\\x00-\\x1f\\x7f?#]");
    private static final List<String> PUBLIC_FIELDS = List.of(
        "contentRevision", "contentDigest", "byteLength", "filename", "title", "language", "mediaType", "encoding",
        "dependencyManifest", "renderingProfileId", "renderingProfileVersion", "scriptDigests");

    static boolean id(String s) {
        return ContentProjection.guid(s) != null;
    }

    static boolean digest(String s) {
        return isMatch(DIGEST, s);
    }

    static boolean path(String s) {
        return s.length() > 0 && s.length() <= 512 && isMatch(PATH, s)
            && !s.contains("..") && !s.contains("//") && !s.contains("/.") && !s.endsWith("/") && !s.endsWith(".");
    }

    static Map<String, Object> error(String code, int status) {
        return ContentProjection.response(Json.object("error", code), status);
    }

    static Map<String, Object> dispatch(String capability, Object request) {
        return Json.object(
            "executionTarget", capability, "executionNamespace", "sidefx:capabilities", "executionScenario", capability,
            "inputType", "json", "dispatchRequest", request);
    }

    static Map<String, Object> refuse(String code) {
        return refuse(code, 400);
    }

    static Map<String, Object> refuse(String code, int status) {
        return dispatch("answer-api-response", error(code, status));
    }

    static Map<String, Object> intent(Object input, String operation) {
        if (!(at(input, "requestBody") instanceof Map<?, ?> rawBody)) throw new InvalidIntent();
        Map<String, Object> body = ContentProjection.asObject(rawBody);
        if (!id(text(at(input, "principalId"))) || !isMatch(IDEMPOTENCY_KEY, text(body.get("idempotencyKey")))) throw new InvalidIntent();
        List<String> fields = operation.equals("publish")
            ? List.of("idempotencyKey", "siteId", "normalizedPath", "audience", "sourceReference", "contentRevision", "contentDigest", "manifestDigest")
            : operation.equals("update")
                ? List.of("idempotencyKey", "expectedPublicationRevision", "sourceReference", "contentRevision", "contentDigest", "manifestDigest")
                : List.of("idempotencyKey", "expectedPublicationRevision");
        for (String key : body.keySet()) if (!fields.contains(key)) throw new InvalidIntent();
        Map<String, Object> intent = Json.object("action", operation, "idempotencyKey", Json.copy(body.get("idempotencyKey")));
        if (operation.equals("publish")) {
            if (!path(text(body.get("normalizedPath"))) || !isMatch(SITE, text(body.get("siteId"))) || !text(body.get("audience")).equals("public")) {
                throw new InvalidIntent();
            }
            intent.put("siteId", Json.copy(body.get("siteId")));
            intent.put("normalizedPath", Json.copy(body.get("normalizedPath")));
            intent.put("audience", "public");
        } else {
            if (!id(text(at(input, "publicationId"))) || !id(text(body.get("expectedPublicationRevision")))) throw new InvalidIntent();
            intent.put("publicationId", Json.copy(at(input, "publicationId")));
            intent.put("expectedPublicationRevision", Json.copy(body.get("expectedPublicationRevision")));
        }
        if (!operation.equals("withdraw")) {
            if (!digest(text(body.get("contentDigest"))) || !text(body.get("contentRevision")).equals(text(body.get("contentDigest")))
                || !digest(text(body.get("manifestDigest")))) {
                throw new InvalidIntent();
            }
            if (!(body.get("sourceReference") instanceof Map<?, ?> reference)) throw new InvalidIntent();
            String kind = text(reference.get("kind"));
            if (kind.equals("owned-artifact") && id(text(reference.get("artifactId"))) && reference.size() == 2) {
                intent.put("sourceReference", Json.object("kind", kind, "artifactId", Json.copy(reference.get("artifactId"))));
            } else if (kind.equals("retained-digest") && text(reference.get("contentDigest")).equals(text(body.get("contentDigest")))
                && reference.size() == 2) {
                intent.put("sourceReference", Json.object("kind", kind, "contentDigest", Json.copy(reference.get("contentDigest"))));
            } else {
                throw new InvalidIntent();
            }
            for (String key : new String[] {"contentRevision", "contentDigest", "manifestDigest"}) intent.put(key, Json.copy(body.get(key)));
        }
        return intent;
    }

    public static Object prepare(Object input, ExecutionContext context) {
        Map<String, Object> config = ContentProjection.config(context);
        String operation = text(config.get("operation"));
        if (operation.equals("withdraw")) {
            if (!text(opt(context.rootInput(), "executionPath")).equals("request")
                || !id(text(opt(context.rootInput(), "requestExecutionId")))) {
                return refuse("CONTENT_REQUEST_CONTEXT_MISSING", 502);
            }
            try {
                Map<String, Object> intent = intent(input, operation);
                Map<String, Object> request = Json.copy(intent);
                request.put("intent", intent);
                request.put("principalId", Json.copy(at(input, "principalId")));
                return dispatch(text(config.get("writerCapabilityId")), request);
            } catch (InvalidIntent invalid) {
                return refuse("CONTENT_WRITE_INVALID");
            }
        }
        if (!operation.equals("public") && !id(text(at(input, "principalId")))) return refuse("CALLER_REQUIRED", 401);
        Map<String, Object> selection = Json.object("operation", operation, "principalId", Json.copy(at(input, "principalId")));
        if (operation.equals("publication") || operation.equals("history")) {
            if (!id(text(at(input, "publicationId")))) return refuse("INVALID_CONTENT_SELECTION");
            selection.put("publicationId", Json.copy(at(input, "publicationId")));
        }
        if (operation.equals("request")) {
            if (!isMatch(IDEMPOTENCY_KEY, text(at(input, "idempotencyKey")))) return refuse("INVALID_CONTENT_SELECTION");
            selection.put("idempotencyKey", Json.copy(at(input, "idempotencyKey")));
        }
        if (operation.equals("public")) {
            String path = text(at(input, "path"));
            if (!id(text(at(input, "targetId"))) || path.length() < 1 || path.length() > 2048 || isMatch(PUBLIC_PATH_REFUSED, path)
                || ContentProjection.split(path, '/').stream().anyMatch(part -> ContentProjection.in(part, "", ".", ".."))) {
                return refuse("CONTENT_NOT_FOUND_OR_DENIED", 404);
            }
            selection.put("targetId", Json.copy(at(input, "targetId")));
            selection.put("path", Json.copy(at(input, "path")));
        }
        for (String key : new String[] {"offset", "limit"}) {
            if (text(at(input, key)).isEmpty()) continue;
            Integer n = ContentProjection.parseInteger(text(at(input, key)));
            boolean limit = key.equals("limit");
            if (n == null || n < (limit ? 1 : 0) || n > (limit ? 100 : 100000)) return refuse("INVALID_CONTENT_SELECTION");
            selection.put(key, (long) n);
        }
        return dispatch(text(config.get("readerCapabilityId")), selection);
    }

    public static Object answer(Object input, ExecutionContext context) {
        Object body = at(input, "result");
        if (text(opt(body, "contractId")).equals("api-response.v1")) return Json.copy(body);
        if (!(body instanceof Map<?, ?>)) return error("CONTENT_PUBLICATION_SERVICE_UNAVAILABLE", 502);
        if (text(at(body, "contractId")).equals("content-write-outcome.v1")) {
            Integer declared = ContentProjection.intOrNull(at(body, "status"));
            int status = declared == null ? 502 : declared;
            return ContentProjection.response(Json.copy(body), status >= 200 && status <= 599 ? status : 502);
        }
        if (text(at(body, "status")).equals("NOT_FOUND")) return error("CONTENT_NOT_FOUND_OR_DENIED", 404);
        if (!text(at(body, "status")).equals("READ")) return error("CONTENT_PUBLICATION_SERVICE_UNAVAILABLE", 502);
        Map<String, Object> result = ContentProjection.asObject(Json.copy(body));
        if (text(result.get("contractId")).equals("published-content.v1") && result.get("descriptor") instanceof Map<?, ?> descriptor) {
            descriptor.keySet().removeIf(key -> !PUBLIC_FIELDS.contains(key));
        }
        return ContentProjection.response(result);
    }
}
