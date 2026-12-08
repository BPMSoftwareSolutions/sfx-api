-- Identity database owner installation, before the catalog publishes the coding agent's reads
-- (features/coding-agent-conversations.feature). Reads only: no stored run, trace or digest changes.
--
-- A conversation lives in the identity database as the caller's own retained runs of the agent's commands: each
-- completed run's stored output (evidence.run_completion.output_json) is one occurrence, agent-occurrence.v1, kept
-- with the principal who admitted the run (evidence.run.principal_id). These procedures read a principal's occurrences
-- back, so a principal reads only their own conversations. Each answers one JSON value, because the declared
-- sql-database-reader carries a single JSON column. Instants are UTC with seven fractional digits and Z.
--
-- To withdraw: DROP PROCEDURE evidence.list_agent_conversations, evidence.read_agent_conversation,
-- evidence.digest_agent_attachment.

-- The caller's conversations, most recently changed first: each conversation an occurrence of send-agent-message
-- named, with its title (the newest arrangement's, else the first message's opening words), project, pin and archive
-- (the newest arrangement that set each), whether its work goes on, and when it last changed. @limit conversations
-- (default 200, 1 to 500).
CREATE OR ALTER PROCEDURE evidence.list_agent_conversations @input nvarchar(max)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @principal uniqueidentifier = TRY_CONVERT(uniqueidentifier, JSON_VALUE(@input, '$.principalId'));
    DECLARE @limit int = COALESCE(TRY_CONVERT(int, JSON_VALUE(@input, '$.limit')), 200);
    IF @limit < 1 SET @limit = 1;
    IF @limit > 500 SET @limit = 500;
    IF @principal IS NULL
    BEGIN
        SELECT N'{"conversations":[]}' AS value;
        RETURN;
    END;
    DECLARE @kept TABLE(
        run_id varchar(128) NOT NULL PRIMARY KEY,
        capability_id nvarchar(512) NOT NULL,
        admitted_at datetimeoffset(7) NOT NULL,
        completed_at datetimeoffset(7) NOT NULL,
        conversation_id nvarchar(80) NOT NULL,
        output_json nvarchar(max) NOT NULL);
    INSERT @kept(run_id, capability_id, admitted_at, completed_at, conversation_id, output_json)
    SELECT r.run_id, r.capability_id, r.admitted_at, c.completed_at, o.conversation_id, c.output_json
    FROM evidence.run AS r
    JOIN evidence.run_completion AS c ON c.run_id = r.run_id
    CROSS APPLY OPENJSON(c.output_json) WITH (
        contract_id nvarchar(100) '$.contractId',
        status nvarchar(32) '$.status',
        conversation_id nvarchar(80) '$.conversationId') AS o
    WHERE r.principal_id = @principal
      AND r.capability_id IN (N'send-agent-message', N'arrange-agent-conversation')
      AND o.contract_id = N'agent-occurrence.v1' AND o.status = N'KEPT' AND o.conversation_id IS NOT NULL;
    DECLARE @conversation TABLE(
        conversation_id nvarchar(80) NOT NULL PRIMARY KEY,
        updated_at datetimeoffset(7) NOT NULL);
    INSERT @conversation(conversation_id, updated_at)
    SELECT TOP (@limit) k.conversation_id, MAX(k.completed_at)
    FROM @kept AS k
    WHERE EXISTS (SELECT 1 FROM @kept AS s WHERE s.conversation_id = k.conversation_id
                                              AND s.capability_id = N'send-agent-message')
    GROUP BY k.conversation_id
    ORDER BY MAX(k.completed_at) DESC;
    SELECT (
        SELECT JSON_QUERY(COALESCE((
                   SELECT v.conversation_id AS conversationId,
                          COALESCE(named.title, opened.title) AS title,
                          placed.project AS project,
                          CAST(COALESCE(pinned.flag, 0) AS bit) AS pinned,
                          CAST(COALESCE(archived.flag, 0) AS bit) AS archived,
                          CAST(0 AS bit) AS working,
                          CONVERT(nvarchar(27), CAST(SWITCHOFFSET(v.updated_at, '+00:00') AS datetime2(7)), 126) + N'Z' AS updatedAt
                   FROM @conversation AS v
                   OUTER APPLY (SELECT TOP (1) CASE WHEN LEN(t.text) > 80 THEN LEFT(t.text, 79) + N'…' ELSE t.text END AS title
                                FROM @kept AS k
                                CROSS APPLY OPENJSON(k.output_json) WITH (text nvarchar(max) '$.text') AS t
                                WHERE k.conversation_id = v.conversation_id AND k.capability_id = N'send-agent-message'
                                ORDER BY k.admitted_at, k.run_id) AS opened
                   OUTER APPLY (SELECT TOP (1) JSON_VALUE(k.output_json, '$.changes.title') AS title
                                FROM @kept AS k
                                WHERE k.conversation_id = v.conversation_id AND k.capability_id = N'arrange-agent-conversation'
                                  AND EXISTS (SELECT 1 FROM OPENJSON(k.output_json, '$.changes') WHERE [key] = N'title')
                                ORDER BY k.admitted_at DESC, k.run_id DESC) AS named
                   OUTER APPLY (SELECT TOP (1) JSON_VALUE(k.output_json, '$.changes.project') AS project
                                FROM @kept AS k
                                WHERE k.conversation_id = v.conversation_id AND k.capability_id = N'arrange-agent-conversation'
                                  AND EXISTS (SELECT 1 FROM OPENJSON(k.output_json, '$.changes') WHERE [key] = N'project')
                                ORDER BY k.admitted_at DESC, k.run_id DESC) AS placed
                   OUTER APPLY (SELECT TOP (1) CASE JSON_VALUE(k.output_json, '$.changes.pinned') WHEN 'true' THEN 1 ELSE 0 END AS flag
                                FROM @kept AS k
                                WHERE k.conversation_id = v.conversation_id AND k.capability_id = N'arrange-agent-conversation'
                                  AND EXISTS (SELECT 1 FROM OPENJSON(k.output_json, '$.changes') WHERE [key] = N'pinned')
                                ORDER BY k.admitted_at DESC, k.run_id DESC) AS pinned
                   OUTER APPLY (SELECT TOP (1) CASE JSON_VALUE(k.output_json, '$.changes.archived') WHEN 'true' THEN 1 ELSE 0 END AS flag
                                FROM @kept AS k
                                WHERE k.conversation_id = v.conversation_id AND k.capability_id = N'arrange-agent-conversation'
                                  AND EXISTS (SELECT 1 FROM OPENJSON(k.output_json, '$.changes') WHERE [key] = N'archived')
                                ORDER BY k.admitted_at DESC, k.run_id DESC) AS archived
                   ORDER BY v.updated_at DESC, v.conversation_id
                   FOR JSON PATH, INCLUDE_NULL_VALUES), N'[]')) AS conversations
        FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES
    ) AS value;
END;
GO
GRANT EXECUTE ON OBJECT::evidence.list_agent_conversations TO sfx_evidence_runtime;
GO

-- One of the caller's conversations: its title, as the list answers it, and every occurrence of it in the order its
-- runs were admitted, each with its run, when the run was admitted and completed, how many seconds it worked, and the
-- occurrence the run kept. A conversation the caller has no message in answers no occurrences.
CREATE OR ALTER PROCEDURE evidence.read_agent_conversation @input nvarchar(max)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @principal uniqueidentifier = TRY_CONVERT(uniqueidentifier, JSON_VALUE(@input, '$.principalId'));
    DECLARE @conversation nvarchar(4000) = JSON_VALUE(@input, '$.conversationId');
    IF @principal IS NULL OR @conversation IS NULL OR LEN(@conversation) > 80
    BEGIN
        SELECT (SELECT @conversation AS conversationId, CAST(NULL AS nvarchar(200)) AS title,
                       JSON_QUERY(N'[]') AS occurrences
                FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES) AS value;
        RETURN;
    END;
    DECLARE @kept TABLE(
        n int NOT NULL PRIMARY KEY,
        run_id varchar(128) NOT NULL,
        capability_id nvarchar(512) NOT NULL,
        admitted_at datetimeoffset(7) NOT NULL,
        completed_at datetimeoffset(7) NOT NULL,
        output_json nvarchar(max) NOT NULL);
    INSERT @kept(n, run_id, capability_id, admitted_at, completed_at, output_json)
    SELECT ROW_NUMBER() OVER (ORDER BY r.admitted_at, r.run_id),
           r.run_id, r.capability_id, r.admitted_at, c.completed_at, c.output_json
    FROM evidence.run AS r
    JOIN evidence.run_completion AS c ON c.run_id = r.run_id
    CROSS APPLY OPENJSON(c.output_json) WITH (
        contract_id nvarchar(100) '$.contractId',
        status nvarchar(32) '$.status',
        conversation_id nvarchar(80) '$.conversationId') AS o
    WHERE r.principal_id = @principal
      AND r.capability_id IN (N'send-agent-message', N'arrange-agent-conversation', N'withdraw-agent-message',
                              N'stop-agent-turn', N'resume-agent-turn')
      AND o.contract_id = N'agent-occurrence.v1' AND o.status = N'KEPT' AND o.conversation_id = @conversation;
    IF NOT EXISTS (SELECT 1 FROM @kept WHERE capability_id = N'send-agent-message')
        DELETE @kept;
    SELECT (
        SELECT @conversation AS conversationId,
               COALESCE(
                   (SELECT TOP (1) JSON_VALUE(k.output_json, '$.changes.title')
                    FROM @kept AS k
                    WHERE k.capability_id = N'arrange-agent-conversation'
                      AND EXISTS (SELECT 1 FROM OPENJSON(k.output_json, '$.changes') WHERE [key] = N'title')
                    ORDER BY k.n DESC),
                   (SELECT TOP (1) CASE WHEN LEN(t.text) > 80 THEN LEFT(t.text, 79) + N'…' ELSE t.text END
                    FROM @kept AS k
                    CROSS APPLY OPENJSON(k.output_json) WITH (text nvarchar(max) '$.text') AS t
                    WHERE k.capability_id = N'send-agent-message'
                    ORDER BY k.n)) AS title,
               JSON_QUERY(COALESCE((
                   SELECT k.run_id AS runId, k.capability_id AS capabilityId,
                          CONVERT(nvarchar(27), CAST(SWITCHOFFSET(k.admitted_at, '+00:00') AS datetime2(7)), 126) + N'Z' AS admittedAt,
                          CONVERT(nvarchar(27), CAST(SWITCHOFFSET(k.completed_at, '+00:00') AS datetime2(7)), 126) + N'Z' AS completedAt,
                          CAST(CASE WHEN k.completed_at > k.admitted_at
                                    THEN DATEDIFF_BIG(millisecond, k.admitted_at, k.completed_at) / 1000.0
                                    ELSE 0 END AS decimal(19, 3)) AS seconds,
                          JSON_QUERY(k.output_json) AS occurrence
                   FROM @kept AS k
                   ORDER BY k.n
                   FOR JSON PATH, INCLUDE_NULL_VALUES), N'[]')) AS occurrences
        FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES
    ) AS value;
END;
GO
GRANT EXECUTE ON OBJECT::evidence.read_agent_conversation TO sfx_evidence_runtime;
GO

-- A file the person keeps, named by the SHA-256 of its bytes: its content arrives as base64, and the answer is the
-- digest and size of the bytes it decodes to, or a null digest when the content is not base64. Reads nothing stored.
CREATE OR ALTER PROCEDURE evidence.digest_agent_attachment @input nvarchar(max)
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @content varchar(max) = (SELECT content FROM OPENJSON(@input) WITH (content varchar(max) '$.content'));
    DECLARE @bytes varbinary(max) = NULL;
    BEGIN TRY
        IF @content IS NOT NULL AND LEN(@content) > 0 AND @content NOT LIKE '%[^A-Za-z0-9+/=]%'
            SET @bytes = CAST(N'' AS xml).value('xs:base64Binary(sql:variable("@content"))', 'varbinary(max)');
    END TRY
    BEGIN CATCH
        SET @bytes = NULL;
    END CATCH;
    SELECT (
        SELECT CASE WHEN @bytes IS NULL THEN NULL
                    ELSE N'sha256:' + LOWER(CONVERT(nvarchar(64), HASHBYTES('SHA2_256', @bytes), 2)) END AS digest,
               CASE WHEN @bytes IS NULL THEN NULL ELSE DATALENGTH(@bytes) END AS size
        FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES
    ) AS value;
END;
GO
GRANT EXECUTE ON OBJECT::evidence.digest_agent_attachment TO sfx_evidence_runtime;
GO
