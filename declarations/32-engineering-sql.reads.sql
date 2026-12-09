-- The API catalogue's engineering reads of the estate's and the identity database's SQL (features/engineering-sql-reads.feature).
-- Reads only: SELECT over the database's own catalog views and the estate's record of engineering changes, nothing to
-- install. tools/build-engineering-catalog.py carries each statement below, from its `-- read:` line to the next, as the
-- statement its capability sends through the declared sql-database-reader (data source sfx-estate-database, or
-- sfx-identity-database for the identity database), which binds the request as @input. Full-line comments are left out
-- of what it carries. Each answers one JSON value, because the reader carries a single JSON column.
--
-- A definition's digest is the SHA-256 of its UTF-8 text as lower-case hex: the digest the estate's record
-- (model.engineering_change before_digest and after_digest) keeps for the same definition. Instants are UTC, ISO 8601,
-- with Z.

-- read: read-estate-sql-inventory
-- Every procedure, function, view, trigger and table the database holds: its schema, name, type, length, the SHA-256
-- of its installed definition, when it last changed, how many objects it uses and is used by, and a table's column
-- count. The same statement reads either database.
SET NOCOUNT ON;
SELECT (SELECT DB_NAME() AS name,
    CONVERT(varchar(27), SYSUTCDATETIME(), 126) + 'Z' AS readAt,
    JSON_QUERY(COALESCE((
        SELECT s.name AS [schema], o.name, RTRIM(o.type) AS type, LEN(m.definition) AS length,
            LOWER(CONVERT(varchar(64), HASHBYTES('SHA2_256', CAST(m.definition COLLATE Latin1_General_100_CI_AS_SC_UTF8 AS varchar(max))), 2)) AS digest,
            CONVERT(varchar(23), o.modify_date, 126) + 'Z' AS modified,
            (SELECT COUNT(DISTINCT d.referenced_id) FROM sys.sql_expression_dependencies d WHERE d.referencing_id = o.object_id AND d.referenced_id IS NOT NULL) AS uses,
            (SELECT COUNT(DISTINCT d.referencing_id) FROM sys.sql_expression_dependencies d WHERE d.referenced_id = o.object_id) AS usedBy,
            CASE WHEN o.type = 'U' THEN (SELECT COUNT(*) FROM sys.columns c WHERE c.object_id = o.object_id) END AS columns
        FROM sys.objects o
        JOIN sys.schemas s ON s.schema_id = o.schema_id
        LEFT JOIN sys.sql_modules m ON m.object_id = o.object_id
        WHERE o.is_ms_shipped = 0 AND o.type IN ('P','FN','IF','TF','V','TR','U')
        ORDER BY s.name, o.type, o.name
        FOR JSON PATH, INCLUDE_NULL_VALUES), N'[]')) AS objects
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES) AS value;

-- read: read-estate-sql-object
-- One estate object whole, named schema.name: its installed definition and its SHA-256, a table's columns, the objects
-- it uses and is used by, and the capability steps whose port binding runs it (a step of a capability's selected
-- version in the current model whose port configuration names the object). An object the database does not hold
-- answers {"status":"NOT_FOUND"}.
SET NOCOUNT ON;
DECLARE @object nvarchar(300) = JSON_VALUE(@input, '$.object');
DECLARE @id int = CASE WHEN PARSENAME(@object, 3) IS NULL AND PARSENAME(@object, 2) IS NOT NULL
    THEN OBJECT_ID(QUOTENAME(PARSENAME(@object, 2)) + N'.' + QUOTENAME(PARSENAME(@object, 1))) END;
IF @id IS NULL OR NOT EXISTS (SELECT 1 FROM sys.objects WHERE object_id = @id AND is_ms_shipped = 0 AND type IN ('P','FN','IF','TF','V','TR','U'))
BEGIN
    SELECT (SELECT N'NOT_FOUND' AS status FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;
DECLARE @name nvarchar(300) = OBJECT_SCHEMA_NAME(@id) + N'.' + OBJECT_NAME(@id);
DECLARE @needle varchar(400) = REPLACE(CONVERT(varchar(300), @name), '_', '[_]');
DECLARE @model bigint = (SELECT estate_model_pk FROM source.current_model WHERE singleton_id = 1);
SELECT (SELECT @name AS object, RTRIM(o.type) AS type,
    LOWER(CONVERT(varchar(64), HASHBYTES('SHA2_256', CAST(m.definition COLLATE Latin1_General_100_CI_AS_SC_UTF8 AS varchar(max))), 2)) AS digest,
    m.definition AS source,
    JSON_QUERY(CASE WHEN o.type = 'U' THEN (
        SELECT c.name,
            LOWER(t.name) + CASE
                WHEN t.name IN ('varchar', 'char', 'varbinary', 'binary') THEN '(' + CASE WHEN c.max_length = -1 THEN 'max' ELSE CONVERT(varchar(10), c.max_length) END + ')'
                WHEN t.name IN ('nvarchar', 'nchar') THEN '(' + CASE WHEN c.max_length = -1 THEN 'max' ELSE CONVERT(varchar(10), c.max_length / 2) END + ')'
                WHEN t.name IN ('decimal', 'numeric') THEN '(' + CONVERT(varchar(10), c.precision) + ', ' + CONVERT(varchar(10), c.scale) + ')'
                WHEN t.name IN ('datetime2', 'time', 'datetimeoffset') THEN '(' + CONVERT(varchar(10), c.scale) + ')'
                ELSE '' END AS type,
            CONVERT(bit, c.is_nullable) AS nullable
        FROM sys.columns c JOIN sys.types t ON t.user_type_id = c.system_type_id
        WHERE c.object_id = @id ORDER BY c.column_id FOR JSON PATH) END) AS columns,
    JSON_QUERY(N'[' + COALESCE((SELECT STRING_AGG(CONVERT(nvarchar(max), N'"' + STRING_ESCAPE(u.name, 'json') + N'"'), N',') WITHIN GROUP (ORDER BY u.name)
        FROM (SELECT DISTINCT OBJECT_SCHEMA_NAME(d.referenced_id) + N'.' + OBJECT_NAME(d.referenced_id) AS name
              FROM sys.sql_expression_dependencies d WHERE d.referencing_id = @id AND d.referenced_id IS NOT NULL) u
        WHERE u.name IS NOT NULL), N'') + N']') AS uses,
    JSON_QUERY(N'[' + COALESCE((SELECT STRING_AGG(CONVERT(nvarchar(max), N'"' + STRING_ESCAPE(u.name, 'json') + N'"'), N',') WITHIN GROUP (ORDER BY u.name)
        FROM (SELECT DISTINCT OBJECT_SCHEMA_NAME(d.referencing_id) + N'.' + OBJECT_NAME(d.referencing_id) AS name
              FROM sys.sql_expression_dependencies d WHERE d.referenced_id = @id) u
        WHERE u.name IS NOT NULL), N'') + N']') AS usedBy,
    JSON_QUERY(COALESCE((SELECT r.capability, r.operation FROM (
            SELECT DISTINCT cap.capability_id AS capability, eo.operation_id AS operation, eo.ordinal
            FROM model.capability_version cv
            JOIN model.estate_definition ed ON ed.semantic_object_definition_pk = cv.semantic_object_definition_pk AND ed.estate_model_pk = @model
            JOIN model.capability cap ON cap.capability_pk = cv.capability_pk
            JOIN model.capability_scenario cs ON cs.capability_version_pk = cv.capability_version_pk
            JOIN model.scenario_event se ON se.scenario_version_pk = cs.scenario_version_pk
            JOIN model.execution_operation eo ON eo.execution_authority_version_pk = se.execution_authority_version_pk
            JOIN model.operation_port_invocation opi ON opi.execution_operation_pk = eo.execution_operation_pk
            JOIN model.port_version pv ON pv.port_version_pk = opi.port_version_pk
            JOIN model.semantic_object_definition sod ON sod.semantic_object_definition_pk = pv.semantic_object_definition_pk
            JOIN source.content_object co ON co.content_object_pk = sod.canonical_content_pk
            WHERE CONVERT(varchar(max), co.content_bytes) LIKE '%' + @needle + '[^A-Za-z0-9_]%') r
        ORDER BY r.capability, r.ordinal FOR JSON PATH), N'[]')) AS runBy
    FROM sys.objects o LEFT JOIN sys.sql_modules m ON m.object_id = o.object_id
    WHERE o.object_id = @id
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES) AS value;

-- read: read-identity-sql-object
-- One identity database object whole, as read-estate-sql-object reads an estate object. The identity database holds no
-- capability, so no step runs its objects.
SET NOCOUNT ON;
DECLARE @object nvarchar(300) = JSON_VALUE(@input, '$.object');
DECLARE @id int = CASE WHEN PARSENAME(@object, 3) IS NULL AND PARSENAME(@object, 2) IS NOT NULL
    THEN OBJECT_ID(QUOTENAME(PARSENAME(@object, 2)) + N'.' + QUOTENAME(PARSENAME(@object, 1))) END;
IF @id IS NULL OR NOT EXISTS (SELECT 1 FROM sys.objects WHERE object_id = @id AND is_ms_shipped = 0 AND type IN ('P','FN','IF','TF','V','TR','U'))
BEGIN
    SELECT (SELECT N'NOT_FOUND' AS status FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;
DECLARE @name nvarchar(300) = OBJECT_SCHEMA_NAME(@id) + N'.' + OBJECT_NAME(@id);
SELECT (SELECT @name AS object, RTRIM(o.type) AS type,
    LOWER(CONVERT(varchar(64), HASHBYTES('SHA2_256', CAST(m.definition COLLATE Latin1_General_100_CI_AS_SC_UTF8 AS varchar(max))), 2)) AS digest,
    m.definition AS source,
    JSON_QUERY(CASE WHEN o.type = 'U' THEN (
        SELECT c.name,
            LOWER(t.name) + CASE
                WHEN t.name IN ('varchar', 'char', 'varbinary', 'binary') THEN '(' + CASE WHEN c.max_length = -1 THEN 'max' ELSE CONVERT(varchar(10), c.max_length) END + ')'
                WHEN t.name IN ('nvarchar', 'nchar') THEN '(' + CASE WHEN c.max_length = -1 THEN 'max' ELSE CONVERT(varchar(10), c.max_length / 2) END + ')'
                WHEN t.name IN ('decimal', 'numeric') THEN '(' + CONVERT(varchar(10), c.precision) + ', ' + CONVERT(varchar(10), c.scale) + ')'
                WHEN t.name IN ('datetime2', 'time', 'datetimeoffset') THEN '(' + CONVERT(varchar(10), c.scale) + ')'
                ELSE '' END AS type,
            CONVERT(bit, c.is_nullable) AS nullable
        FROM sys.columns c JOIN sys.types t ON t.user_type_id = c.system_type_id
        WHERE c.object_id = @id ORDER BY c.column_id FOR JSON PATH) END) AS columns,
    JSON_QUERY(N'[' + COALESCE((SELECT STRING_AGG(CONVERT(nvarchar(max), N'"' + STRING_ESCAPE(u.name, 'json') + N'"'), N',') WITHIN GROUP (ORDER BY u.name)
        FROM (SELECT DISTINCT OBJECT_SCHEMA_NAME(d.referenced_id) + N'.' + OBJECT_NAME(d.referenced_id) AS name
              FROM sys.sql_expression_dependencies d WHERE d.referencing_id = @id AND d.referenced_id IS NOT NULL) u
        WHERE u.name IS NOT NULL), N'') + N']') AS uses,
    JSON_QUERY(N'[' + COALESCE((SELECT STRING_AGG(CONVERT(nvarchar(max), N'"' + STRING_ESCAPE(u.name, 'json') + N'"'), N',') WITHIN GROUP (ORDER BY u.name)
        FROM (SELECT DISTINCT OBJECT_SCHEMA_NAME(d.referencing_id) + N'.' + OBJECT_NAME(d.referencing_id) AS name
              FROM sys.sql_expression_dependencies d WHERE d.referenced_id = @id) u
        WHERE u.name IS NOT NULL), N'') + N']') AS usedBy,
    JSON_QUERY(N'[]') AS runBy
    FROM sys.objects o LEFT JOIN sys.sql_modules m ON m.object_id = o.object_id
    WHERE o.object_id = @id
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES) AS value;

-- read: read-engineering-change-record
-- The estate's record of engineering changes (model.engineering_change), oldest first, a page of 1,000 changes at a time:
-- each change, when, its kind, mode, disposition and evidence, and every object it changed with the SHA-256 of the
-- definition before and after. @input.after is the cursor a page answered as next: the record's own key of the last
-- change it held. next is null on the last page.
SET NOCOUNT ON;
DECLARE @after bigint = COALESCE(TRY_CONVERT(bigint, JSON_VALUE(@input, '$.after')), 0);
DECLARE @page int = 1000;
DECLARE @changes TABLE(change_id uniqueidentifier NOT NULL PRIMARY KEY, first_pk bigint NOT NULL);
INSERT @changes(change_id, first_pk)
SELECT TOP (@page + 1) change_id, MIN(engineering_change_pk)
FROM model.engineering_change
GROUP BY change_id
HAVING MIN(engineering_change_pk) > @after
ORDER BY MIN(engineering_change_pk);
DECLARE @more bit = CASE WHEN (SELECT COUNT(*) FROM @changes) > @page THEN 1 ELSE 0 END;
IF @more = 1 DELETE FROM @changes WHERE first_pk = (SELECT MAX(first_pk) FROM @changes);
DECLARE @last bigint = (SELECT MAX(first_pk) FROM @changes);
SELECT (SELECT CASE WHEN @more = 1 THEN CONVERT(varchar(20), @last) END AS next,
    JSON_QUERY(COALESCE((
        SELECT LOWER(CONVERT(varchar(36), k.change_id)) AS changeId,
            CONVERT(varchar(27), h.changed_at, 126) + 'Z' AS at,
            h.change_kind AS kind, COALESCE(h.mode, '') AS mode, COALESCE(h.disposition, '') AS disposition,
            COALESCE(h.evidence_kind, '') AS evidence, COALESCE(h.note, N'') AS note,
            JSON_QUERY((SELECT LEFT(COALESCE(e.object_name, N''), 300) AS object, COALESCE(e.object_type, '') AS type,
                    LOWER(CONVERT(varchar(64), e.before_digest, 2)) AS before, LOWER(CONVERT(varchar(64), e.after_digest, 2)) AS after
                FROM model.engineering_change e WHERE e.change_id = k.change_id
                ORDER BY e.engineering_change_pk FOR JSON PATH, INCLUDE_NULL_VALUES)) AS objects
        FROM @changes k
        CROSS APPLY (SELECT TOP (1) x.changed_at, x.change_kind, x.mode, x.disposition, x.evidence_kind, x.note
                     FROM model.engineering_change x WHERE x.change_id = k.change_id ORDER BY x.engineering_change_pk) h
        ORDER BY k.first_pk
        FOR JSON PATH, INCLUDE_NULL_VALUES), N'[]')) AS changes
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES) AS value;

-- read: read-retained-sql-source
-- A source the estate's record retained, by its SHA-256: a digest the record names for a SQL object (a change's source,
-- or a definition before or after it) whose bytes the estate keeps (source.content_object) and hash to it. Anything
-- else answers {"status":"NOT_FOUND"}.
SET NOCOUNT ON;
DECLARE @digest varchar(64) = LOWER(JSON_VALUE(@input, '$.digest'));
DECLARE @key binary(32) = CASE WHEN LEN(@digest) = 64 AND @digest NOT LIKE '%[^0-9a-f]%' THEN CONVERT(binary(32), @digest, 2) END;
IF @key IS NULL
   OR NOT EXISTS (SELECT 1 FROM model.engineering_change WHERE object_type IN ('PROCEDURE', 'FUNCTION', 'VIEW', 'TABLE', 'TRIGGER')
                  AND (source_digest = @key OR before_digest = @key OR after_digest = @key))
   OR NOT EXISTS (SELECT 1 FROM source.content_object WHERE content_digest = @key AND HASHBYTES('SHA2_256', content_bytes) = @key)
BEGIN
    SELECT (SELECT N'NOT_FOUND' AS status FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;
SELECT (SELECT TOP (1) @digest AS digest,
        CONVERT(nvarchar(max), CONVERT(varchar(max), co.content_bytes) COLLATE Latin1_General_100_BIN2_UTF8) AS source
    FROM source.content_object co WHERE co.content_digest = @key
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
