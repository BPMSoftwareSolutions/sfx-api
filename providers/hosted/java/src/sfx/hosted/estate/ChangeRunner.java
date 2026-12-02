package sfx.hosted.estate;

import java.sql.CallableStatement;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import java.sql.Types;
import java.time.LocalDateTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;
import scenario.kernel.adapters.JsonDocuments;
import scenario.kernel.kernel.bootstrap.DeclaredChange;
import scenario.kernel.kernel.bootstrap.DeclaredChange.PreparedChange;
import scenario.kernel.kernel.bootstrap.DeclaredChange.ProcedureResult;
import scenario.kernel.kernel.bootstrap.ExecuteDeclaredChange;

/**
 * The host's declared-change runner for a Java kernel (SDA host-bound port
 * sda-kernel-declared-change-runner-port.v1, H3). C# runs a declared change in
 * its own code (DeclaredChangeRunner.cs, KV-001); a Java kernel binds this.
 *
 * <p>As C#: the envelope is checked, then one fresh connection holds one
 * serializable transaction. The model is pinned under the shared applock, the
 * kernel ground's authority is read on the pin, and SDA's Java declared-change
 * law prepares, admits and executes the change on this transaction, with the
 * statements C#'s SqlDeclaredChangeSession sends. {@code install} commits and
 * {@code preflight} rolls back; the receipt is C#'s.
 */
public final class ChangeRunner {
    static final String SCOPE = "SELECT @@TRANCOUNT AS transaction_count, XACT_STATE() AS transaction_state, "
        + "transaction_isolation_level AS isolation_level FROM sys.dm_exec_sessions WHERE session_id=@@SPID;";
    static final String GUARD = "SELECT t.object_id, t.parent_id, t.is_disabled, "
        + "CONVERT(varchar(64), HASHBYTES('SHA2_256', m.definition), 2) AS definition_digest "
        + "FROM sys.triggers t JOIN sys.tables p ON p.object_id=t.parent_id "
        + "JOIN sys.schemas s ON s.schema_id=p.schema_id "
        + "JOIN sys.sql_modules m ON m.object_id=t.object_id "
        + "WHERE s.name=@schema AND p.name=@table AND t.name=@trigger;";
    static final String INSTANT = "SELECT SYSDATETIME() AS observed_at;";
    static final String GRANT_TARGET = "SELECT o.object_id, o.type, o.modify_date FROM sys.objects o JOIN sys.schemas s ON s.schema_id=o.schema_id "
        + "WHERE s.name=@grantSchema AND o.name=@grantName;";
    /** SqlClient sends a command with NVarChar(128) parameters as sp_executesql with these declarations. */
    static final String GUARD_CALL = "EXEC sp_executesql ?, N'@schema nvarchar(128),@table nvarchar(128),@trigger nvarchar(128)',?,?,?";
    static final String GRANT_TARGET_CALL = "EXEC sp_executesql ?, N'@grantSchema nvarchar(128),@grantName nvarchar(128)',?,?";
    /** The installer by parameter name, with its return value, as SqlClient's stored-procedure call binds it. */
    static final String INSTALLER_CALL = "{call sp_executesql(?, ?, ?%s)}";
    private static final Pattern GRANT_TARGET_NAME = Pattern.compile("^[A-Za-z_][A-Za-z0-9_]*\\.[A-Za-z_][A-Za-z0-9_]*$");

    private ChangeRunner() {}

    /** The bound port's export: one declared-change.v1 envelope in, C#'s receipt out. */
    public static Map<String, Object> execute(Map<String, Object> configuration, Map<String, Object> change) throws Exception {
        Object mode = configuration == null ? null : configuration.get("mode");
        if (!"preflight".equals(mode) && !"install".equals(mode)) throw new IllegalStateException("DECLARED_CHANGE_RUNNER_MODE_INVALID");
        validateEnvelope(change);
        int timeout = configuration.get("requestTimeoutMs") instanceof Number ms ? ms.intValue()
            : EstateReadProvider.DEFAULT_REQUEST_TIMEOUT_MS;
        try (EstateConnection session = EstateConnection.forChange(EstateReadProvider.connect(configuration), timeout)) {
            boolean committed = false;
            try {
                Map<String, Object> pinned = session.beginChange();
                PreparedChange plan = DeclaredChange.prepareDeclaredChange(session.changeAuthority(), change);
                plan = ExecuteDeclaredChange.admitChange(plan, (readId, input, options) -> session.changeRead(readId, input));
                Map<String, Object> result = DeclaredChange.executePreparedChange(plan, new Transaction(session));
                if ("install".equals(mode)) {
                    session.commit();
                    committed = true;
                }
                return receipt(plan, pinned, (String) mode, committed, result);
            } finally {
                if (!committed) {
                    try {
                        session.rollback();
                    } catch (SQLException ignored) {
                        // The session is closing.
                    }
                }
            }
        }
    }

    /** DeclaredChange.ValidateEnvelope, which C# runs before it connects. */
    static void validateEnvelope(Map<String, Object> change) {
        if (change == null || !"declared-change.v1".equals(change.get("contractId"))
            || !(change.get("changeKind") instanceof String kind) || !(change.get("payload") instanceof Map<?, ?>)
            || !List.of("contractId", "changeKind", "payload", "grantExecuteOn").containsAll(change.keySet())) {
            throw new IllegalStateException("DECLARED_CHANGE_ENVELOPE_INVALID");
        }
        if (!change.containsKey("grantExecuteOn")) return;
        if (!(change.get("grantExecuteOn") instanceof List<?> targets) || targets.isEmpty()) {
            throw new IllegalStateException("DECLARED_CHANGE_GRANT_TARGET_INVALID:" + kind);
        }
        for (Object target : targets) {
            if (!(target instanceof String name) || !GRANT_TARGET_NAME.matcher(name).matches()) {
                throw new IllegalStateException("DECLARED_CHANGE_GRANT_TARGET_INVALID:" + kind);
            }
        }
    }

    /** DeclaredChangeRunner.Receipt: the admitted before-state and the installer's recordsets. */
    static Map<String, Object> receipt(PreparedChange plan, Map<String, Object> pinned, String mode, boolean committed,
                                       Map<String, Object> result) {
        Map<String, Object> receipt = new LinkedHashMap<>();
        receipt.put("contractId", "declared-change-receipt.v1");
        receipt.put("changeId", result.get("changeId"));
        receipt.put("changeKind", result.get("changeKind"));
        receipt.put("authorityDigest", plan.authorityDigest());
        receipt.put("parametersDigest", plan.parametersDigest());
        receipt.put("modelId", Long.toString(((Number) pinned.get("estate_model_pk")).longValue()));
        receipt.put("mode", mode);
        receipt.put("disposition", committed ? "COMMITTED" : "ROLLED_BACK");
        receipt.put("guardsRestored", result.get("guardsRestored"));
        receipt.put("before", plan.admissionResult());
        receipt.put("result", result.get("recordsets"));
        if (result.get("grants") instanceof List<?> grants && !grants.isEmpty()) receipt.put("grants", grants);
        return receipt;
    }

    /** SqlDeclaredChangeSession over the change's transaction: C#'s fixed statements and its installer call. */
    static final class Transaction implements DeclaredChange.DeclaredChangeTransaction {
        private final EstateConnection session;
        private final Connection connection;

        Transaction(EstateConnection session) {
            this.session = session;
            this.connection = session.connection();
        }

        @Override
        public boolean realizesSourceKind(String sourceKind) {
            return "tsql".equals(sourceKind);
        }

        @Override
        public void assertScope() throws Exception {
            try (Statement command = statement(); ResultSet row = command.executeQuery(SCOPE)) {
                boolean valid = row.next() && row.getLong(1) == 1 && row.getInt(2) == 1 && row.getInt(3) == 4;
                if (!valid) throw new IllegalStateException("DECLARED_CHANGE_TRANSACTION_REQUIRED");
            }
        }

        @Override
        public Map<String, Object> observeGuard(Map<String, Object> guard) throws Exception {
            try (PreparedStatement command = prepared(GUARD_CALL, GUARD, text(guard, "schema"), text(guard, "table"), text(guard, "trigger"));
                 ResultSet row = first(command)) {
                if (row == null || !row.next()) throw new IllegalStateException("DECLARED_CHANGE_GUARD_NOT_FOUND:" + guard.get("trigger"));
                Map<String, Object> state = new LinkedHashMap<>();
                state.put("object_id", row.getLong(1));
                state.put("parent_id", row.getLong(2));
                state.put("is_disabled", row.getBoolean(3));
                state.put("definition_digest", row.getString(4));
                return state;
            }
        }

        @Override
        public void setGuardDisabled(Map<String, Object> guard, boolean disabled) throws Exception {
            String schema = quote(text(guard, "schema"));
            session.run((disabled ? "DISABLE" : "ENABLE") + " TRIGGER " + schema + "." + quote(text(guard, "trigger"))
                + " ON " + schema + "." + quote(text(guard, "table")) + ";");
        }

        @Override
        public Object observeInstant() throws Exception {
            try (Statement command = statement(); ResultSet rows = command.executeQuery(INSTANT)) {
                if (!rows.next() || rows.getMetaData().getColumnCount() != 1) return null;
                LocalDateTime observedAt = rows.getObject(1, LocalDateTime.class);
                return rows.next() ? null : observedAt;
            }
        }

        @Override
        public List<Map<String, Object>> observeGrantTarget(Map<String, Object> target) throws Exception {
            try (PreparedStatement command = prepared(GRANT_TARGET_CALL, GRANT_TARGET, text(target, "schema"), text(target, "name"));
                 ResultSet rows = first(command)) {
                List<Map<String, Object>> found = new ArrayList<>();
                while (rows != null && rows.next()) {
                    Map<String, Object> state = new LinkedHashMap<>();
                    state.put("object_id", rows.getLong(1));
                    state.put("type", rows.getString(2));
                    state.put("modify_date", rows.getObject(3, LocalDateTime.class));
                    found.add(state);
                }
                return found;
            }
        }

        @Override
        public void grantExecute(Map<String, Object> target, String grantee) throws Exception {
            session.run("GRANT EXECUTE ON OBJECT::" + quote(text(target, "schema")) + "." + quote(text(target, "name"))
                + " TO " + quote(grantee) + ";");
        }

        @Override
        @SuppressWarnings("unchecked")
        public ProcedureResult executeProcedure(String name, Map<String, Object> parameters) throws Exception {
            String[] parts = name.split("\\.", -1);
            StringBuilder call = new StringBuilder("EXEC @return_value=").append(quote(parts[0])).append('.').append(quote(parts[1]));
            StringBuilder declarations = new StringBuilder("@return_value int OUTPUT");
            List<String> values = new ArrayList<>();
            for (Map.Entry<String, Object> parameter : parameters.entrySet()) {
                call.append(values.isEmpty() ? " " : ",").append('@').append(parameter.getKey()).append("=@").append(parameter.getKey());
                declarations.append(",@").append(parameter.getKey()).append(" nvarchar(max)");
                values.add(json(parameter.getValue()));
            }
            call.append(';');
            try (CallableStatement command = connection.prepareCall(String.format(INSTALLER_CALL, ", ?".repeat(values.size())))) {
                command.setQueryTimeout(session.timeoutSeconds());
                command.setNString(1, call.toString());
                command.setNString(2, declarations.toString());
                command.registerOutParameter(3, Types.INTEGER);
                for (int index = 0; index < values.size(); index++) command.setNString(4 + index, values.get(index));
                List<List<Map<String, Object>>> recordsets = new ArrayList<>();
                boolean rows = command.execute();
                while (true) {
                    if (rows) {
                        try (ResultSet result = command.getResultSet()) {
                            recordsets.add(EstateConnection.rows(result));
                        }
                    } else if (command.getUpdateCount() == -1) {
                        break;
                    }
                    rows = command.getMoreResults();
                }
                // SqlDataReader's do/while reads the first result even when the procedure returns none.
                if (recordsets.isEmpty()) recordsets.add(new ArrayList<>());
                int returned = command.getInt(3);
                long returnValue = command.wasNull() ? Long.MIN_VALUE : returned;
                return new ProcedureResult(returnValue, (List<List<Map<String, Object>>>) SqlValues.forKernel(recordsets));
            }
        }

        private Statement statement() throws SQLException {
            Statement command = connection.createStatement();
            command.setQueryTimeout(session.timeoutSeconds());
            return command;
        }

        private PreparedStatement prepared(String call, String statement, String... values) throws SQLException {
            PreparedStatement command = connection.prepareStatement(call);
            command.setQueryTimeout(session.timeoutSeconds());
            command.setNString(1, statement);
            for (int index = 0; index < values.length; index++) command.setNString(2 + index, values[index]);
            return command;
        }

        private static ResultSet first(PreparedStatement command) throws SQLException {
            return command.execute() ? command.getResultSet() : null;
        }
    }

    /** DeclaredChange's Quote: one bracketed identifier. */
    static String quote(String identifier) {
        return "[" + identifier.replace("]", "]]") + "]";
    }

    private static String text(Map<String, Object> value, String member) {
        if (!(value.get(member) instanceof String text)) throw new IllegalStateException("DECLARED_CHANGE_IDENTIFIER_INVALID:" + member);
        return text;
    }

    /** JsonNode.ToJsonString with UnsafeRelaxedJsonEscaping, as C# binds an installer parameter. */
    static String json(Object value) {
        StringBuilder text = new StringBuilder();
        write(value, text);
        return text.toString();
    }

    private static void write(Object value, StringBuilder text) {
        if (value == null) {
            text.append("null");
        } else if (value instanceof String string) {
            SqlValues.quote(string, text);
        } else if (value instanceof Boolean flag) {
            text.append(flag);
        } else if (value instanceof Map<?, ?> map) {
            text.append('{');
            boolean first = true;
            for (Map.Entry<?, ?> entry : map.entrySet()) {
                if (!first) text.append(',');
                first = false;
                SqlValues.quote(String.valueOf(entry.getKey()), text);
                text.append(':');
                write(entry.getValue(), text);
            }
            text.append('}');
        } else if (value instanceof List<?> items) {
            text.append('[');
            for (int index = 0; index < items.size(); index++) {
                if (index > 0) text.append(',');
                write(items.get(index), text);
            }
            text.append(']');
        } else {
            text.append(JsonDocuments.compact(value));
        }
    }
}
