package sfx.hosted.estate;

import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.ResultSetMetaData;
import java.sql.SQLException;
import java.sql.Statement;
import java.sql.Types;
import java.util.ArrayList;
import java.util.Base64;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import scenario.kernel.adapters.JsonDocuments;

/**
 * One private estate connection and the envelope it serves, as the C# kernel's
 * resident session holds them (SDA bootstrap/SqlResidentSessionGround.cs,
 * DatabaseResidentSession.cs, DatabaseReadSession.cs, DataAccess.cs). The
 * connection states ARITHABORT once; each envelope is one transaction under the
 * shared model-write applock and the coherence pin, resolves the boot data-access
 * authority (reused while the estate's reuse key is unchanged), digests the
 * declared model definitions, takes the declared impersonation and keeps its
 * cookie. Every read runs the authority's declared statement with the pinned
 * parameters and answers C#'s result envelope. The envelope ends with the revert
 * and the rollback. No statement but the kernel ground's own is kept here: the
 * estate declares the rest.
 */
public final class EstateConnection implements AutoCloseable {
    static final String AUTHORITY_ID = "sda-kernel-boot-data-access.v1";
    static final String GROUND_READ = """
        SELECT co.byte_length,
               LOWER(CONVERT(varchar(64),co.content_digest,2)) AS content_digest,
               co.content_bytes
        FROM analysis.v_selected_semantic_definition d
        JOIN source.content_object co
          ON co.content_digest=CONVERT(binary(32),REPLACE(JSON_VALUE(d.definition_json,'$.semantics.contentDigest'),'sha256:',''),2)
        WHERE d.estate_model_pk=@estate_model_pk
          AND d.object_kind='AUTHORITY'
          AND d.declared_id=N'sda-kernel-boot-data-access.v1'
        """;
    static final String SESSION_SETUP = "SET ARITHABORT ON;";
    // C#'s SqlTransaction begins an explicit transaction. The JDBC driver's auto-commit off is implicit_transactions
    // instead, under which the pin's EXEC sp_getapplock @LockOwner='Transaction' starts no transaction and is refused.
    // So the connection stays in auto-commit and each envelope begins and ends its transaction itself.
    static final String BEGIN = "BEGIN TRANSACTION;";
    static final String BEGIN_SERIALIZABLE = "SET TRANSACTION ISOLATION LEVEL SERIALIZABLE; BEGIN TRANSACTION;";
    static final String COMMIT = "COMMIT TRANSACTION;";
    static final String ROLLBACK = "IF @@TRANCOUNT > 0 ROLLBACK TRANSACTION;";
    static final String PIN_APPLOCK = "DECLARE @r int; EXEC @r=sys.sp_getapplock @Resource='sidefx:model-write',"
        + "@LockMode='Shared',@LockOwner='Transaction',@LockTimeout=30000; "
        + "IF @r<0 THROW 51000,'Cannot pin inspection model',1;";
    static final String PIN_MODEL = "SELECT m.estate_model_pk,"
        + "'sha256:'+LOWER(CONVERT(varchar(64),s.snapshot_digest,2)) snapshot_id,"
        + "'sha256:'+LOWER(CONVERT(varchar(64),m.mapping_manifest_digest,2)) projection_id "
        + "FROM source.current_model cm WITH(HOLDLOCK) "
        + "JOIN source.estate_model m ON m.estate_model_pk=cm.estate_model_pk "
        + "JOIN source.estate_snapshot s ON s.estate_snapshot_pk=m.estate_snapshot_pk "
        + "WHERE cm.singleton_id=1";
    /** SqlClient sends a parameterized command as sp_executesql with these declarations. */
    static final String PINNED_CALL = "EXEC sp_executesql ?, N'@input nvarchar(max),@estate_model_pk bigint,"
        + "@snapshot_id varchar(71),@projection_id varchar(71),@view_definition_digest varchar(71)',?,?,?,?,?";
    static final String REVERT = "REVERT WITH COOKIE = ?;";
    static final String REUSE_GENERATION = "reuse-generation";
    static final int MAXIMUM_ROW_LIMIT = 100000;

    private final Connection connection;
    private final int queryRowLimit;
    private final int timeoutSeconds;
    private Ground ground;
    private Envelope envelope;

    /** The ground the connection resolved, kept while the estate's reuse key is unchanged. */
    private record Ground(Object reuseKey, Map<String, Object> authority, String viewDefinitionDigest) {}

    /** One open envelope: its pin and the impersonation cookie its end reverts. */
    private record Envelope(Map<String, Object> pinned, Map<String, Object> authority, byte[] cookie) {}

    EstateConnection(Connection connection, int queryRowLimit, int requestTimeoutMs) throws SQLException {
        this.connection = connection;
        this.queryRowLimit = queryRowLimit;
        this.timeoutSeconds = Math.max(1, (int) Math.ceil(Math.max(1, requestTimeoutMs) / 1000.0));
        run(SESSION_SETUP);
    }

    /**
     * A declared change's session (C# DeclaredChangeRunner): a fresh connection without the read session's setup.
     * Its reads are not limited, as C#'s runner reads them.
     */
    static EstateConnection forChange(Connection connection, int requestTimeoutMs) {
        return new EstateConnection(connection, requestTimeoutMs);
    }

    private EstateConnection(Connection connection, int requestTimeoutMs) {
        this.connection = connection;
        this.queryRowLimit = 0;
        this.timeoutSeconds = Math.max(1, (int) Math.ceil(Math.max(1, requestTimeoutMs) / 1000.0));
    }

    /** One fixed batch on the connection. */
    void run(String statement) throws SQLException {
        try (Statement batch = connection.createStatement()) {
            batch.setQueryTimeout(timeoutSeconds);
            batch.execute(statement);
        }
    }

    /** Rolls the transaction back, as C#'s SqlTransaction does when it is not committed. */
    void rollback() throws SQLException {
        run(ROLLBACK);
    }

    boolean open() {
        try {
            return !connection.isClosed();
        } catch (SQLException failure) {
            return false;
        }
    }

    // ------------------------------------------------------------------ envelope

    /** Begins one envelope (DatabaseResidentSession.BeginEnvelopeAsync); a failure rolls it back. */
    synchronized void begin() throws Exception {
        if (envelope != null) throw new IllegalStateException("DATABASE_RESIDENT_ENVELOPE_ALREADY_OPEN");
        Map<String, Object> pinned = null;
        byte[] cookie = null;
        try {
            run(BEGIN);
            pinned = pin();
            Map<String, Object> authority;
            Map<String, Object> reuseRow;
            if (ground != null) pinned.put("view_definition_digest", ground.viewDefinitionDigest());
            if (ground == null) {
                authority = groundAuthority(pinned);
                reuseRow = reuseRow(pinned, authority);
                ground = refresh(authority, reuseRow.get("reuse_key"));
            } else {
                reuseRow = reuseRow(pinned, ground.authority());
                if (Objects.equals(JsonDocuments.canonicalize(reuseRow.get("reuse_key")), JsonDocuments.canonicalize(ground.reuseKey()))) {
                    authority = ground.authority();
                } else {
                    authority = groundAuthority(pinned);
                    ground = refresh(authority, reuseRow.get("reuse_key"));
                }
            }
            pinned.put("view_definition_digest", ground.viewDefinitionDigest());
            cookie = impersonate(statement(sessionPolicy(authority), "impersonation"));
            if (cookie == null) throw new IllegalStateException("SESSION_POLICY_IMPERSONATION_NOT_REVERTIBLE");
            envelope = new Envelope(pinned, authority, cookie);
        } catch (Exception failure) {
            if (cookie != null) {
                try {
                    revert(cookie);
                } catch (SQLException unreverted) {
                    close();
                    throw new IllegalStateException("SESSION_POLICY_IMPERSONATION_NOT_REVERTIBLE", unreverted);
                }
            }
            try {
                rollback();
            } catch (SQLException ignored) {
                // The envelope's own failure is the cause.
            }
            throw failure;
        }
    }

    /** Ends the envelope: the revert, then the rollback. A connection that cannot revert is closed. */
    synchronized boolean end() {
        Envelope ending = envelope;
        envelope = null;
        if (ending == null) return open();
        boolean reverted = true;
        try {
            revert(ending.cookie());
        } catch (SQLException failure) {
            reverted = false;
        }
        try {
            rollback();
        } catch (SQLException failure) {
            reverted = false;
        }
        if (!reverted) close();
        return reverted && open();
    }

    // ------------------------------------------------------------------ a declared change's session

    /**
     * Begins a declared change (DeclaredChangeRunner.ExecuteAsync): a serializable transaction, the shared model pin
     * and the kernel ground's authority. A change is not impersonated and pins no view definitions.
     */
    synchronized Map<String, Object> beginChange() throws Exception {
        if (envelope != null) throw new IllegalStateException("DATABASE_RESIDENT_ENVELOPE_ALREADY_OPEN");
        run(BEGIN_SERIALIZABLE);
        Map<String, Object> pinned = pin();
        envelope = new Envelope(pinned, groundAuthority(pinned), null);
        return new LinkedHashMap<>(pinned);
    }

    Map<String, Object> changeAuthority() {
        return envelope.authority();
    }

    /**
     * One declared read on the change's data access (DataAccess.ReadBuiltInAsync over QueryPinnedAsync): the
     * declared tsql statement on the pin, answering its recordsets alone, unlimited, as C#'s runner reads them.
     */
    synchronized Map<String, Object> changeRead(String readId, Object input) throws Exception {
        Envelope active = envelope;
        if (active == null) throw new IllegalStateException("DATABASE_RESIDENT_ENVELOPE_NOT_OPEN");
        Map<String, Object> entry = declaredRead(active.authority(), readId);
        String statement = declaredStatement(entry, readId);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("recordsets", SqlValues.forKernel(query(statement, input, active.pinned())));
        checkResultMapping(entry, result, readId);
        return result;
    }

    void commit() throws SQLException {
        run(COMMIT);
    }

    Connection connection() {
        return connection;
    }

    int timeoutSeconds() {
        return timeoutSeconds;
    }

    @Override
    public void close() {
        try {
            connection.close();
        } catch (SQLException ignored) {
            // Teardown cannot change the disposition.
        }
    }

    // ------------------------------------------------------------------ reads

    /**
     * One declared read on the envelope (DataAccess.ReadBuiltInAsync and
     * ReadQuerySession.QueryAsync): the declared tsql statement with the pinned
     * parameters, normalized, limited and identified as C# identifies it.
     */
    synchronized Map<String, Object> read(Map<String, Object> request) throws Exception {
        Envelope active = envelope;
        if (active == null) throw new IllegalStateException("DATABASE_RESIDENT_ENVELOPE_NOT_OPEN");
        if (!(request.get("readId") instanceof String readId) || readId.isEmpty()) {
            throw new IllegalStateException("DECLARED_READ_REQUEST_INVALID");
        }
        Map<String, Object> entry = declaredRead(active.authority(), readId);
        String statement = declaredStatement(entry, readId);
        Map<String, Object> options = request.get("options") instanceof Map<?, ?> declared ? cast(declared) : Map.of();
        int rowLimit = options.get("rowLimit") instanceof Number limit ? limit.intValue() : queryRowLimit;
        if (Boolean.TRUE.equals(options.get("retainObjects"))) throw new IllegalStateException("DATABASE_READ_SESSION_MEMORY_ONLY");
        if (statement.isBlank()) throw new IllegalStateException("QUERY_TEXT_REQUIRED");
        if (rowLimit < 1 || rowLimit > MAXIMUM_ROW_LIMIT) throw new IllegalStateException("INVALID_QUERY_ROW_LIMIT");
        Map<String, Object> result = measuredRead(active, statement, request.get("input"), rowLimit);
        checkResultMapping(entry, result, readId);
        return result;
    }

    synchronized Map<String, Object> graphRead(String statement, Object input) throws Exception {
        if (envelope == null) throw new IllegalStateException("DATABASE_RESIDENT_ENVELOPE_NOT_OPEN");
        return measuredRead(envelope, statement, input, 1);
    }

    private Map<String, Object> measuredRead(Envelope active, String statement, Object input, int rowLimit) throws Exception {
        List<List<Map<String, Object>>> recordsets = query(statement, input, active.pinned());
        boolean truncated = false;
        List<Object> limited = new ArrayList<>();
        List<Object> rowCounts = new ArrayList<>();
        List<Object> rowDigests = new ArrayList<>();
        for (List<Map<String, Object>> rows : recordsets) {
            if (rows.size() > rowLimit) truncated = true;
            List<Map<String, Object>> kept = new ArrayList<>(rows.subList(0, Math.min(rowLimit, rows.size())));
            limited.add(kept);
            rowCounts.add(kept.size());
            List<Object> stableRows = new ArrayList<>();
            for (Map<String, Object> row : kept) stableRows.add(SqlValues.stable(row));
            rowDigests.add(stableRows);
        }
        Map<String, Object> pinned = active.pinned();
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("snapshotId", pinned.get("snapshot_id"));
        result.put("projectionDigest", pinned.get("projection_id"));
        result.put("viewDefinitionDigest", pinned.get("view_definition_digest"));
        result.put("queryDigest", SqlValues.digestBytes(statement.getBytes(StandardCharsets.UTF_8)));
        result.put("resultDigest", SqlValues.hashValue(rowDigests));
        result.put("resultObjectDigest", SqlValues.hashValue(limited));
        result.put("resultCanonicalization", "sorted-multiset-per-recordset.v1");
        result.put("objectRetention", "MEMORY_ONLY");
        result.put("rowLimit", rowLimit);
        result.put("truncated", truncated);
        result.put("rowCounts", rowCounts);
        result.put("disposition", truncated ? "READ_QUERY_TRUNCATED" : "READ_QUERY_COMPLETE");
        result.put("recordsets", SqlValues.forKernel(limited));
        if (input != null) result.put("inputDigest", SqlValues.hashValue(input));
        return result;
    }

    // ------------------------------------------------------------------ the envelope's own reads

    private Map<String, Object> pin() throws SQLException {
        try (Statement applock = connection.createStatement()) {
            applock.setQueryTimeout(timeoutSeconds);
            applock.execute(PIN_APPLOCK);
        }
        try (Statement model = connection.createStatement()) {
            model.setQueryTimeout(timeoutSeconds);
            try (ResultSet row = model.executeQuery(PIN_MODEL)) {
                if (!row.next()) throw new IllegalStateException("NO_LOADED_SNAPSHOT");
                Map<String, Object> pinned = new LinkedHashMap<>();
                pinned.put("estate_model_pk", row.getLong(1));
                pinned.put("snapshot_id", row.getString(2));
                pinned.put("projection_id", row.getString(3));
                return pinned;
            }
        }
    }

    /** DataAccess.LoadAuthorityAsync: the kernel ground's one fixed read, digest-checked. */
    private Map<String, Object> groundAuthority(Map<String, Object> pinned) throws Exception {
        List<List<Map<String, Object>>> recordsets = query(GROUND_READ, null, pinned);
        if (recordsets.isEmpty() || recordsets.get(0).isEmpty()) {
            throw new IllegalStateException("DATA_ACCESS_AUTHORITY_NOT_DECLARED:" + AUTHORITY_ID);
        }
        Map<String, Object> record = recordsets.get(0).get(0);
        byte[] bytes = contentBytes(record.get("content_bytes"));
        String digest = HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(bytes));
        if (record.get("content_digest") instanceof String declared && !declared.isEmpty() && !declared.equalsIgnoreCase(digest)) {
            throw new IllegalStateException("DATA_ACCESS_AUTHORITY_CONTENT_DIVERGED:" + AUTHORITY_ID);
        }
        Object parsed;
        try {
            parsed = JsonDocuments.parse(new String(bytes, StandardCharsets.UTF_8));
        } catch (RuntimeException malformed) {
            throw new IllegalStateException("DATA_ACCESS_AUTHORITY_MALFORMED:" + AUTHORITY_ID);
        }
        if (!(parsed instanceof Map<?, ?> authority) || !(authority.get("reads") instanceof List<?> reads)) {
            throw new IllegalStateException("DATA_ACCESS_AUTHORITY_MALFORMED:" + AUTHORITY_ID);
        }
        // As the C# DataAccess refuses the authority when it is constructed.
        java.util.Set<String> readIds = new java.util.HashSet<>();
        for (Object raw : reads) {
            if (!(raw instanceof Map<?, ?> entry)) continue;
            if (!(entry.get("readId") instanceof String readId)) throw new IllegalStateException("DATA_ACCESS_READ_ID_REQUIRED");
            if (!readIds.add(readId)) throw new IllegalStateException("DATA_ACCESS_READ_ID_DUPLICATED:" + readId);
        }
        return cast(authority);
    }

    private static byte[] contentBytes(Object value) {
        if (value instanceof String text) return Base64.getDecoder().decode(text);
        if (value instanceof Map<?, ?> record && record.get("base64") instanceof String encoded) return Base64.getDecoder().decode(encoded);
        throw new IllegalStateException("DATA_ACCESS_AUTHORITY_CONTENT_UNREADABLE");
    }

    /** DatabaseResidentSession.ReadReuseRowAsync: the declared reuse row on the pinned session. */
    private Map<String, Object> reuseRow(Map<String, Object> pinned, Map<String, Object> authority) throws Exception {
        Map<String, Object> entry = declaredRead(authority, REUSE_GENERATION);
        List<List<Map<String, Object>>> recordsets = query(declaredStatement(entry, REUSE_GENERATION), null, pinned);
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("recordsets", recordsets);
        checkResultMapping(entry, result, REUSE_GENERATION);
        Map<String, Object> row = recordsets.isEmpty() || recordsets.get(0).isEmpty() ? null : recordsets.get(0).get(0);
        if (row == null || row.get("reuse_key") == null) throw new IllegalStateException("REUSE_GENERATION_ROW_NOT_DECLARED");
        return row;
    }

    /** DatabaseResidentSession.RefreshAsync: the declared model definitions, digested as the view identity. */
    private Ground refresh(Map<String, Object> authority, Object reuseKey) throws SQLException {
        String statement = statement(sessionPolicy(authority), "modelDefinitions");
        List<Object> definitions = new ArrayList<>();
        try (Statement read = connection.createStatement()) {
            read.setQueryTimeout(timeoutSeconds);
            try (ResultSet rows = read.executeQuery(statement)) {
                while (rows.next()) {
                    Map<String, Object> definition = new LinkedHashMap<>();
                    definition.put("object_name", rows.getString(1));
                    definition.put("type", rows.getString(2));
                    definition.put("definition", rows.getString(3));
                    definitions.add(definition);
                }
            }
        }
        String digest = SqlValues.digestBytes(SqlValues.stable(definitions).getBytes(StandardCharsets.UTF_8));
        return new Ground(reuseKey, authority, digest);
    }

    /** The declared impersonation as a plain batch, and the cookie its first row returns. */
    private byte[] impersonate(String statement) throws SQLException {
        try (Statement impersonation = connection.createStatement()) {
            impersonation.setQueryTimeout(timeoutSeconds);
            boolean rows = impersonation.execute(statement);
            while (true) {
                if (rows) {
                    try (ResultSet result = impersonation.getResultSet()) {
                        if (!result.next()) return null;
                        int column;
                        try {
                            column = result.findColumn("cookie");
                        } catch (SQLException absent) {
                            return null;
                        }
                        return result.getBytes(column);
                    }
                }
                if (impersonation.getUpdateCount() == -1) return null;
                rows = impersonation.getMoreResults();
            }
        }
    }

    /** SqlResidentSessionGround.RevertAsync: the cookie bound as varbinary(8000). */
    private void revert(byte[] cookie) throws SQLException {
        try (PreparedStatement revert = connection.prepareStatement(REVERT)) {
            revert.setQueryTimeout(timeoutSeconds);
            revert.setBytes(1, cookie);
            revert.execute();
        }
    }

    /** DatabaseReadSession.QueryPinnedAsync: the statement with @input and the four pinned parameters. */
    private List<List<Map<String, Object>>> query(String statement, Object input, Map<String, Object> pinned) throws SQLException {
        try (PreparedStatement command = connection.prepareStatement(PINNED_CALL)) {
            command.setQueryTimeout(timeoutSeconds);
            command.setNString(1, statement);
            if (input == null) command.setNull(2, Types.NVARCHAR);
            else command.setNString(2, JsonDocuments.compact(input));
            command.setLong(3, ((Number) pinned.get("estate_model_pk")).longValue());
            command.setString(4, (String) pinned.get("snapshot_id"));
            command.setString(5, (String) pinned.get("projection_id"));
            if (pinned.get("view_definition_digest") instanceof String digest) command.setString(6, digest);
            else command.setNull(6, Types.VARCHAR);
            List<List<Map<String, Object>>> recordsets = new ArrayList<>();
            boolean rows = command.execute();
            while (true) {
                if (rows) {
                    try (ResultSet result = command.getResultSet()) {
                        recordsets.add(rows(result));
                    }
                } else if (command.getUpdateCount() == -1) {
                    break;
                }
                rows = command.getMoreResults();
            }
            return recordsets;
        }
    }

    static List<Map<String, Object>> rows(ResultSet result) throws SQLException {
        ResultSetMetaData columns = result.getMetaData();
        int count = columns.getColumnCount();
        List<Map<String, Object>> rows = new ArrayList<>();
        while (result.next()) {
            Map<String, Object> row = new LinkedHashMap<>();
            for (int index = 1; index <= count; index++) {
                row.put(columns.getColumnLabel(index),
                    SqlValues.column(result, index, columns.getColumnType(index), columns.getColumnTypeName(index)));
            }
            rows.add(row);
        }
        return rows;
    }

    // ------------------------------------------------------------------ the declared authority

    private static Map<String, Object> declaredRead(Map<String, Object> authority, String readId) {
        Map<String, Object> found = null;
        for (Object raw : (List<?>) authority.get("reads")) {
            if (!(raw instanceof Map<?, ?> entry)) continue;
            if (!(entry.get("readId") instanceof String id)) throw new IllegalStateException("DATA_ACCESS_READ_ID_REQUIRED");
            if (id.equals(readId)) {
                if (found != null) throw new IllegalStateException("DATA_ACCESS_READ_ID_DUPLICATED:" + readId);
                found = cast(entry);
            }
        }
        if (found == null) throw new IllegalStateException("DATA_ACCESS_READ_NOT_DECLARED:" + readId);
        return found;
    }

    /** The default source registry's tsql realization (DataAccessSources.cs); no other kind is served. */
    private static String declaredStatement(Map<String, Object> entry, String readId) {
        if (!(entry.get("sourceKind") instanceof String sourceKind) || sourceKind.isBlank()) {
            throw new IllegalStateException("DATA_ACCESS_SOURCE_KIND_REQUIRED:" + readId);
        }
        if (!"tsql".equals(sourceKind)) throw new IllegalStateException("DATA_ACCESS_SOURCE_KIND_NOT_RESOLVED:" + sourceKind + ":" + readId);
        if (!(entry.get("statement") instanceof String statement) || statement.isBlank()) {
            throw new IllegalStateException("DATA_ACCESS_STATEMENT_MISSING:" + readId);
        }
        return statement;
    }

    private static Map<String, Object> sessionPolicy(Map<String, Object> authority) {
        if (!(authority.get("sessionPolicy") instanceof Map<?, ?> policy)) {
            throw new IllegalStateException("DATA_ACCESS_SESSION_POLICY_NOT_DECLARED");
        }
        return cast(policy);
    }

    private static String statement(Map<String, Object> policy, String member) {
        Object declared = policy.get(member) instanceof Map<?, ?> entry ? entry.get("statement") : null;
        if (!(declared instanceof String statement) || statement.isBlank()) {
            throw new IllegalStateException("DATA_ACCESS_SESSION_POLICY_STATEMENT_NOT_DECLARED:" + member);
        }
        return statement;
    }

    /** DataAccess.CheckResultMapping: every declared recordset index is present. */
    private static void checkResultMapping(Map<String, Object> entry, Map<String, Object> result, String readId) {
        Object mapping = entry.get("resultMapping") instanceof Map<?, ?> declared ? declared.get("recordsets") : null;
        if (!(mapping instanceof List<?> declaredRecordsets) || declaredRecordsets.isEmpty()) return;
        if (!(result.get("recordsets") instanceof List<?> recordsets)) {
            throw new IllegalStateException("DATA_ACCESS_RESULT_RECORDSETS_MISSING:" + readId);
        }
        for (Object recordset : declaredRecordsets) {
            if (!(recordset instanceof Map<?, ?> declared) || !(declared.get("index") instanceof Number index)) {
                throw new IllegalStateException("DATA_ACCESS_RESULT_MAPPING_MISMATCH:" + readId);
            }
            if (index.intValue() < 0 || index.intValue() >= recordsets.size()) {
                throw new IllegalStateException("DATA_ACCESS_RESULT_MAPPING_MISMATCH:" + readId + ":" + index.intValue());
            }
        }
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> cast(Object value) {
        return (Map<String, Object>) value;
    }
}
