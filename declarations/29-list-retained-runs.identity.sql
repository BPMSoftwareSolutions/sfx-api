-- Identity database owner installation, before the API release that declares
-- GET /sfx/v1/retained-runs. Reads only: no stored run, trace or digest changes.
-- Lists one principal's runs, newest first, as one JSON value, because the
-- declared sql-database-reader carries a single JSON column (evidence.list_runs
-- answers a rowset). Instants are UTC with seven fractional digits and Z.
-- A page holds @limit runs (default 50, 1 to 200); "before" is the admission of
-- its last run when an earlier run exists, else null.
CREATE OR ALTER PROCEDURE evidence.list_run_summaries @input nvarchar(max)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @principal uniqueidentifier = TRY_CONVERT(uniqueidentifier, JSON_VALUE(@input, '$.principalId'));
    DECLARE @capability nvarchar(4000) = NULLIF(JSON_VALUE(@input, '$.capabilityId'), N'');
    DECLARE @before_text nvarchar(4000) = NULLIF(JSON_VALUE(@input, '$.before'), N'');
    DECLARE @before datetimeoffset(7) = TRY_CONVERT(datetimeoffset(7), @before_text, 127);
    DECLARE @limit int = COALESCE(TRY_CONVERT(int, JSON_VALUE(@input, '$.limit')), 50);
    IF @limit < 1 SET @limit = 1;
    IF @limit > 200 SET @limit = 200;
    -- An unreadable bound lists nothing rather than the newest page.
    IF @principal IS NULL OR LEN(@capability) > 512 OR (@before_text IS NOT NULL AND @before IS NULL)
    BEGIN
        SELECT N'{"runs":[],"before":null}' AS value;
        RETURN;
    END;
    DECLARE @page TABLE(
        n int NOT NULL PRIMARY KEY,
        run_id varchar(128) NOT NULL,
        capability_id nvarchar(512) NOT NULL,
        namespace_id nvarchar(256) NOT NULL,
        admitted_at datetimeoffset(7) NOT NULL,
        completed_at datetimeoffset(7) NULL,
        state nvarchar(64) NULL,
        exit_code int NULL,
        capture_status nvarchar(16) NOT NULL);
    INSERT @page(n, run_id, capability_id, namespace_id, admitted_at, completed_at, state, exit_code, capture_status)
    SELECT TOP (@limit + 1)
           ROW_NUMBER() OVER (ORDER BY r.admitted_at DESC, r.run_id),
           r.run_id, r.capability_id, r.namespace_id, r.admitted_at, c.completed_at,
           JSON_VALUE(c.run_json, '$.state'), TRY_CONVERT(int, JSON_VALUE(c.run_json, '$.exitCode')),
           CASE WHEN c.run_id IS NULL THEN N'capturing' WHEN c.trace_complete = 1 THEN N'complete' ELSE N'incomplete' END
    FROM evidence.run AS r
    LEFT JOIN evidence.run_completion AS c ON c.run_id = r.run_id
    WHERE r.principal_id = @principal
      AND (@capability IS NULL OR r.capability_id = @capability)
      AND (@before IS NULL OR r.admitted_at < @before)
    ORDER BY r.admitted_at DESC, r.run_id;
    SELECT (
        SELECT JSON_QUERY(COALESCE((
                   SELECT run_id AS runId, capability_id AS capabilityId, namespace_id AS namespaceId,
                          CONVERT(nvarchar(27), CAST(SWITCHOFFSET(admitted_at, '+00:00') AS datetime2(7)), 126) + N'Z' AS admittedAt,
                          CONVERT(nvarchar(27), CAST(SWITCHOFFSET(completed_at, '+00:00') AS datetime2(7)), 126) + N'Z' AS completedAt,
                          state, exit_code AS exitCode, capture_status AS captureStatus
                   FROM @page WHERE n <= @limit ORDER BY n
                   FOR JSON PATH, INCLUDE_NULL_VALUES), N'[]')) AS runs,
               (SELECT CONVERT(nvarchar(27), CAST(SWITCHOFFSET(admitted_at, '+00:00') AS datetime2(7)), 126) + N'Z'
                FROM @page WHERE n = @limit AND EXISTS (SELECT 1 FROM @page WHERE n > @limit)) AS before
        FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES
    ) AS value;
END;
GO
GRANT EXECUTE ON OBJECT::evidence.list_run_summaries TO sfx_evidence_runtime;
GO
