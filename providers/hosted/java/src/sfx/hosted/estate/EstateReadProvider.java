package sfx.hosted.estate;

import java.net.URL;
import java.net.URLClassLoader;
import java.nio.file.Path;
import java.sql.Connection;
import java.sql.Driver;
import java.sql.SQLException;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.Properties;
import java.util.function.Consumer;
import scenario.kernel.platform.SemanticExecutionGraphScheduler;

/**
 * sfx-sqlserver-read-provider.v1 for SDA's Java kernel: the estate's declared
 * reads answered as the C# kernel's built-in reads answer them (ADR-0016's
 * conforming shape: engine code on the host, the database bound as data).
 *
 * <p>The host declares it as a factory provider for the mechanic its declared-read
 * graph binds in place of {@code sda-kernel-built-in-read.v1}. Its cell's input is
 * a declared-read-request.v1 and its outcome a declared-read-result.v1. The
 * cell's binding configuration names the connection:
 * {@code connectionEnvironment} (the environment variable holding a JDBC URL or
 * an ADO.NET connection string), {@code driverPath} (the mssql-jdbc jar),
 * {@code queryRowLimit} and {@code requestTimeoutMs}.
 *
 * <p>Each delivery is one envelope, keyed on the delivery lifetime SDA hands
 * every provider of the configured capability's graph (declared-read port rule
 * D18): its first read begins the envelope on a pooled connection, every read of
 * the delivery shares that pin and impersonation, and the lifetime's release ends
 * the envelope and returns the connection, as the C# resident session's envelope
 * ends with the delivery.
 */
public final class EstateReadProvider {
    static final String LIFETIME = "deliveryLifetime";
    static final int DEFAULT_QUERY_ROW_LIMIT = 1000;
    static final int DEFAULT_REQUEST_TIMEOUT_MS = 600000;

    /** Opens one estate connection; tests supply their own. */
    @FunctionalInterface
    public interface Connector {
        Connection connect(Map<String, Object> configuration) throws Exception;
    }

    private static volatile Connector connector = EstateReadProvider::connectByDriver;
    private static final Map<Object, Held> ENVELOPES = new IdentityHashMap<>();
    private static final Map<String, Deque<EstateConnection>> IDLE = new HashMap<>();
    private static final Map<String, Driver> DRIVERS = new HashMap<>();

    /** One delivery's envelope, begun once however many of its reads arrive together. */
    private static final class Held {
        EstateConnection connection;
    }

    private EstateReadProvider() {}

    /** One fresh, unpooled connection (DatabaseConnectBoundary.Create), for a declared change. */
    static Connection connect(Map<String, Object> configuration) {
        try {
            return connector.connect(configuration);
        } catch (Exception failure) {
            throw new IllegalStateException("DATABASE_CONNECTION_FAILED:" + failure.getClass().getSimpleName(), failure);
        }
    }

    /** Replaces how connections are opened (tests); null restores the JDBC driver. */
    public static void connector(Connector replacement) {
        connector = replacement == null ? EstateReadProvider::connectByDriver : replacement;
        synchronized (ENVELOPES) {
            for (Deque<EstateConnection> idle : IDLE.values()) idle.forEach(EstateConnection::close);
            IDLE.clear();
        }
    }

    /** The declared factory: the provider for one configured capability's graph, in one delivery's lifetime. */
    public static SemanticExecutionGraphScheduler.Provider create(Map<String, Object> context) {
        Object lifetime = context == null ? null : context.get(LIFETIME);
        return (input, graph) -> {
            if (!(lifetime instanceof Consumer<?>)) throw new IllegalStateException("ESTATE_READ_DELIVERY_LIFETIME_MISSING");
            if (!(input instanceof Map<?, ?> request)) throw new IllegalStateException("DECLARED_READ_REQUEST_INVALID");
            Map<String, Object> configuration = configuration(graph);
            EstateConnection envelope = envelope(lifetime, configuration);
            return new SemanticExecutionGraphScheduler.ProviderOutcome(envelope.read(cast(request)));
        };
    }

    private static EstateConnection envelope(Object lifetime, Map<String, Object> configuration) throws Exception {
        Held held;
        synchronized (ENVELOPES) {
            held = ENVELOPES.computeIfAbsent(lifetime, ignored -> new Held());
        }
        synchronized (held) {
            if (held.connection != null) return held.connection;
            String key = String.valueOf(configuration.get("connectionEnvironment")) + "\0" + configuration.get("driverPath");
            EstateConnection connection = take(key, configuration);
            try {
                connection.begin();
            } catch (Exception failure) {
                synchronized (ENVELOPES) {
                    ENVELOPES.remove(lifetime);
                }
                give(key, connection, connection.end());
                throw failure;
            }
            held.connection = connection;
            @SuppressWarnings("unchecked")
            Consumer<AutoCloseable> register = (Consumer<AutoCloseable>) lifetime;
            register.accept(() -> {
                synchronized (ENVELOPES) {
                    ENVELOPES.remove(lifetime);
                }
                give(key, connection, connection.end());
            });
            return connection;
        }
    }

    private static EstateConnection take(String key, Map<String, Object> configuration) throws Exception {
        synchronized (ENVELOPES) {
            Deque<EstateConnection> idle = IDLE.get(key);
            while (idle != null && !idle.isEmpty()) {
                EstateConnection candidate = idle.pop();
                if (candidate.open()) return candidate;
            }
        }
        int rowLimit = configuration.get("queryRowLimit") instanceof Number limit ? limit.intValue() : DEFAULT_QUERY_ROW_LIMIT;
        int timeout = configuration.get("requestTimeoutMs") instanceof Number ms ? ms.intValue() : DEFAULT_REQUEST_TIMEOUT_MS;
        Connection opened;
        try {
            opened = connector.connect(configuration);
        } catch (Exception failure) {
            throw new IllegalStateException("DATABASE_CONNECTION_FAILED:" + failure.getClass().getSimpleName(), failure);
        }
        return new EstateConnection(opened, rowLimit, timeout);
    }

    private static void give(String key, EstateConnection connection, boolean reusable) {
        if (!reusable) {
            connection.close();
            return;
        }
        synchronized (ENVELOPES) {
            IDLE.computeIfAbsent(key, ignored -> new ArrayDeque<>()).push(connection);
        }
    }

    /** The invoking cell's binding configuration. */
    private static Map<String, Object> configuration(SemanticExecutionGraphScheduler.ExecutionContext graph) {
        Map<String, Object> cell = graph == null ? null : graph.configuration();
        Object binding = cell == null ? null : cell.get("binding");
        Object configuration = binding instanceof Map<?, ?> map ? map.get("configuration") : null;
        if (!(configuration instanceof Map<?, ?> declared)) throw new IllegalStateException("ESTATE_READ_CONFIGURATION_ABSENT");
        return cast(declared);
    }

    // ------------------------------------------------------------------ the JDBC connection

    private static Connection connectByDriver(Map<String, Object> configuration) throws Exception {
        if (!(configuration.get("connectionEnvironment") instanceof String variable) || variable.isEmpty()) {
            throw new IllegalStateException("ESTATE_READ_CONNECTION_NOT_DECLARED");
        }
        String declared = System.getenv(variable);
        if (declared == null || declared.isEmpty()) throw new IllegalStateException("CREDENTIAL_NOT_AVAILABLE:" + variable);
        int timeout = configuration.get("requestTimeoutMs") instanceof Number ms ? ms.intValue() : DEFAULT_REQUEST_TIMEOUT_MS;
        Properties properties = new Properties();
        String url = jdbcUrl(declared, properties);
        properties.setProperty("loginTimeout", Integer.toString(Math.max(1, timeout / 1000)));
        Connection connection = driver(configuration.get("driverPath")).connect(url, properties);
        if (connection == null) throw new SQLException("ESTATE_READ_DRIVER_REFUSED_URL");
        return connection;
    }

    private static Driver driver(Object driverPath) throws Exception {
        String path = driverPath instanceof String text ? text : "";
        synchronized (DRIVERS) {
            Driver loaded = DRIVERS.get(path);
            if (loaded != null) return loaded;
            ClassLoader loader = path.isEmpty() ? EstateReadProvider.class.getClassLoader()
                : new URLClassLoader(new URL[] {Path.of(path).toUri().toURL()}, EstateReadProvider.class.getClassLoader());
            loaded = (Driver) Class.forName("com.microsoft.sqlserver.jdbc.SQLServerDriver", true, loader)
                .getDeclaredConstructor().newInstance();
            DRIVERS.put(path, loaded);
            return loaded;
        }
    }

    /**
     * A JDBC URL as declared, or one made from an ADO.NET connection string, so
     * the Java and C# kernels can share the host's one credential. Server and
     * port become the URL; the other keys become driver properties.
     */
    static String jdbcUrl(String declared, Properties properties) {
        if (declared.regionMatches(true, 0, "jdbc:", 0, 5)) return declared;
        Map<String, String> keys = new LinkedHashMap<>();
        for (String part : declared.split(";")) {
            int equals = part.indexOf('=');
            if (equals <= 0) continue;
            keys.put(part.substring(0, equals).trim().toLowerCase(Locale.ROOT), part.substring(equals + 1).trim());
        }
        String server = first(keys, "server", "data source", "address", "addr", "network address");
        if (server == null) throw new IllegalStateException("INVALID_OR_MISSING_SQL_CONNECTION_CONFIGURATION");
        if (server.regionMatches(true, 0, "tcp:", 0, 4)) server = server.substring(4);
        String host = server;
        String port = null;
        int comma = server.indexOf(',');
        if (comma > 0) {
            host = server.substring(0, comma).trim();
            port = server.substring(comma + 1).trim();
        }
        put(properties, "databaseName", first(keys, "database", "initial catalog"));
        put(properties, "user", first(keys, "user id", "uid", "user"));
        put(properties, "password", first(keys, "password", "pwd"));
        put(properties, "encrypt", first(keys, "encrypt"));
        put(properties, "trustServerCertificate", first(keys, "trustservercertificate", "trust server certificate"));
        put(properties, "hostNameInCertificate", first(keys, "hostnameincertificate", "host name in certificate"));
        put(properties, "authentication", first(keys, "authentication"));
        put(properties, "applicationName", first(keys, "application name", "app"));
        return "jdbc:sqlserver://" + host + (port == null ? "" : ":" + port);
    }

    private static String first(Map<String, String> keys, String... names) {
        for (String name : names) {
            if (keys.get(name) != null) return keys.get(name);
        }
        return null;
    }

    private static void put(Properties properties, String name, String value) {
        if (value != null) properties.setProperty(name, value);
    }

    @SuppressWarnings("unchecked")
    private static Map<String, Object> cast(Object value) {
        return (Map<String, Object>) value;
    }
}
