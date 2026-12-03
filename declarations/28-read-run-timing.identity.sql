-- Identity database owner installation, before publishing the API declaration.
-- No stored run document or evidence digest changes. The existing authorized
-- evidence read must succeed before the declaration requests this projection.
CREATE OR ALTER PROCEDURE evidence.read_run_timing @input nvarchar(max)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @principal uniqueidentifier = TRY_CONVERT(uniqueidentifier, JSON_VALUE(@input, '$.principalId'));
    DECLARE @id nvarchar(4000) = JSON_VALUE(@input, '$.runId');
    SELECT COALESCE((
        SELECT r.run_id AS runId,
               CONVERT(datetimeoffset(7), r.admitted_at) AS admittedAt,
               CONVERT(datetimeoffset(7), c.completed_at) AS completedAt
        FROM evidence.run AS r
        JOIN evidence.run_completion AS c ON c.run_id = r.run_id
        WHERE r.principal_id = @principal AND LEN(@id) <= 128
          AND r.run_id = CONVERT(varchar(128), @id)
        FOR JSON PATH, WITHOUT_ARRAY_WRAPPER
    ), N'{}') AS value;
END;
GO
GRANT EXECUTE ON OBJECT::evidence.read_run_timing TO sfx_evidence_runtime;
GO
