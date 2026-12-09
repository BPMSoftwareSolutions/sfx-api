-- The coding agent's reads of the estate database for read-code-into-circuit (features/coding-agent-code.feature),
-- sent through the declared sql-database-reader on sfx-estate-database by tools/build-agent-catalog.py. Each read is the
-- text from its `-- read: <name>` line to the next. Full-line comments are not sent. Read-only.

-- read: read-code-file
-- A code file the person attached, as read-code-into-circuit reads it: its content arrives as base64. The answer is
-- the SHA-256 and size of the bytes it decodes to, its text as UTF-8 with its lines numbered from 1, and the catalogue
-- capabilities whose names share the most words with the code, each with its promise, so an outside call the code
-- makes can be weighed against them. ask-model, http-exchange and sql-database-reader are always weighed. A content
-- that is not base64, or not UTF-8 text, answers its status with nothing else. A request the command refused sends its
-- fault and no content, and its fault is the status answered. A file read answers too the rules and the schema the
-- model reads it by, which tools/agent_code.py declares before the statement as @rules and @schema.
SET NOCOUNT ON;
DECLARE @fault nvarchar(80) = (SELECT fault FROM OPENJSON(@input) WITH (fault nvarchar(80) '$.fault'));
IF @fault IS NOT NULL
BEGIN
    SELECT (SELECT @fault AS status FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;
DECLARE @content varchar(max) = (SELECT content FROM OPENJSON(@input) WITH (content varchar(max) '$.content'));
DECLARE @bytes varbinary(max) = NULL;
BEGIN TRY
    IF @content IS NOT NULL AND LEN(@content) > 0 AND @content NOT LIKE '%[^A-Za-z0-9+/=]%'
        SET @bytes = CAST(N'' AS xml).value('xs:base64Binary(sql:variable("@content"))', 'varbinary(max)');
END TRY
BEGIN CATCH
    SET @bytes = NULL;
END CATCH;
IF @bytes IS NULL
BEGIN
    SELECT (SELECT N'NOT_BASE64' AS status FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;
DECLARE @digest nvarchar(80) = N'sha256:' + LOWER(CONVERT(nvarchar(64), HASHBYTES('SHA2_256', @bytes), 2));
DECLARE @size bigint = DATALENGTH(@bytes);
IF LEFT(@bytes, 3) = 0xEFBBBF SET @bytes = SUBSTRING(@bytes, 4, DATALENGTH(@bytes));
DECLARE @text nvarchar(max) = CONVERT(nvarchar(max), CONVERT(varchar(max), @bytes) COLLATE Latin1_General_100_BIN2_UTF8);
SET @text = REPLACE(REPLACE(@text, NCHAR(13) + NCHAR(10), NCHAR(10)), NCHAR(13), NCHAR(10));
IF @text IS NULL OR CHARINDEX(NCHAR(65533), @text) > 0 OR CHARINDEX(NCHAR(0), @text) > 0
BEGIN
    SELECT (SELECT N'NOT_TEXT' AS status, @digest AS digest, @size AS size FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;
DECLARE @lines TABLE (n int NOT NULL PRIMARY KEY, line nvarchar(max) NOT NULL);
INSERT @lines (n, line)
SELECT CONVERT(int, s.ordinal), s.value FROM STRING_SPLIT(@text, NCHAR(10), 1) s;
-- A last newline ends the file's last line; it opens no line of its own.
DELETE @lines WHERE n = (SELECT MAX(n) FROM @lines) AND line = N'' AND (SELECT COUNT(*) FROM @lines) > 1;
DECLARE @count int = (SELECT COUNT(*) FROM @lines);
DECLARE @width int = LEN(CONVERT(nvarchar(12), @count));
DECLARE @numbered nvarchar(max) = (SELECT STRING_AGG(CONVERT(nvarchar(max), RIGHT(REPLICATE(N' ', @width) + CONVERT(nvarchar(12), n), @width) + N'| ' + line), NCHAR(10)) WITHIN GROUP (ORDER BY n) FROM @lines);
-- The code's words: its identifiers and strings, split at anything but a letter or digit.
DECLARE @marks nvarchar(64) = N'(){}[]<>.,;:=+-*/"''`!?@#$%^&|~\_' + NCHAR(9) + NCHAR(10);
DECLARE @flat nvarchar(max) = TRANSLATE(@text COLLATE Latin1_General_100_BIN2, @marks, REPLICATE(N' ', LEN(@marks)));
DECLARE @words TABLE (word nvarchar(200) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY);
INSERT @words (word)
SELECT DISTINCT LOWER(w.value) FROM STRING_SPLIT(@flat, N' ') w
WHERE LEN(w.value) BETWEEN 3 AND 200 AND w.value NOT LIKE N'%[^A-Za-z0-9]%' AND w.value NOT LIKE N'[0-9]%';
DECLARE @e bigint = (SELECT estate_model_pk FROM source.current_model WHERE singleton_id = 1);
-- Each capability's name split into its words; a word shared by many names weighs less than a rare one.
DECLARE @parts TABLE (capability_id nvarchar(512) COLLATE DATABASE_DEFAULT NOT NULL, semantic_object_pk bigint NOT NULL,
                      part nvarchar(200) COLLATE DATABASE_DEFAULT NOT NULL);
INSERT @parts (capability_id, semantic_object_pk, part)
SELECT DISTINCT c.capability_id, c.semantic_object_pk, p.value
FROM model.capability c
JOIN model.identity_namespace n ON n.namespace_pk = c.namespace_pk
CROSS APPLY STRING_SPLIT(c.capability_id, N'-') p
WHERE n.namespace_id = N'sidefx:capabilities' AND LEN(p.value) >= 3 AND p.value NOT LIKE N'v[0-9]%';
DECLARE @weight TABLE (part nvarchar(200) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY, w int NOT NULL);
INSERT @weight (part, w) SELECT part, 1000 / COUNT(*) FROM @parts GROUP BY part;
DECLARE @scored TABLE (capability_id nvarchar(512) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY, semantic_object_pk bigint NOT NULL, score int NOT NULL);
INSERT @scored (capability_id, semantic_object_pk, score)
SELECT p.capability_id, p.semantic_object_pk, SUM(g.w)
FROM @parts p JOIN @weight g ON g.part = p.part
WHERE EXISTS (SELECT 1 FROM @words w WHERE w.word = p.part OR w.word = p.part + N's' OR p.part = w.word + N's')
GROUP BY p.capability_id, p.semantic_object_pk;
-- The providers every outside call can be bound to are always weighed.
MERGE @scored AS t
USING (SELECT c.capability_id, c.semantic_object_pk FROM model.capability c JOIN model.identity_namespace n ON n.namespace_pk = c.namespace_pk
       WHERE n.namespace_id = N'sidefx:capabilities' AND c.capability_id IN (N'ask-model', N'http-exchange', N'sql-database-reader')) AS s
ON t.capability_id = s.capability_id COLLATE DATABASE_DEFAULT
WHEN MATCHED THEN UPDATE SET score = t.score + 100000
WHEN NOT MATCHED THEN INSERT (capability_id, semantic_object_pk, score) VALUES (s.capability_id, s.semantic_object_pk, 100000);
DECLARE @top TABLE (capability_id nvarchar(512) COLLATE DATABASE_DEFAULT NOT NULL PRIMARY KEY, semantic_object_pk bigint NOT NULL, score int NOT NULL);
INSERT @top SELECT TOP (27) capability_id, semantic_object_pk, score FROM @scored WHERE score > 0 ORDER BY score DESC, capability_id;
SELECT (
    SELECT N'READ' AS status, @digest AS digest, @size AS size, @count AS lineCount, @text AS [text], @numbered AS numbered,
           @rules AS rules, JSON_QUERY(@schema) AS [schema],
           JSON_QUERY(ISNULL((
               SELECT t.capability_id AS capability,
                      LEFT(COALESCE(JSON_VALUE(b.body, N'$.semantics.authority.experience.promise'),
                                    JSON_VALUE(b.body, N'$.semantics.authority.userStory.intent'), N''), 400) AS promise
               FROM @top t
               OUTER APPLY (
                   SELECT TOP (1) CONVERT(nvarchar(max), CONVERT(varchar(max), co.content_bytes) COLLATE Latin1_General_100_BIN2_UTF8) AS body
                   FROM model.semantic_object_definition d
                   JOIN model.estate_definition ed ON ed.semantic_object_definition_pk = d.semantic_object_definition_pk AND ed.estate_model_pk = @e
                   JOIN source.content_object co ON co.content_object_pk = d.canonical_content_pk
                   WHERE d.semantic_object_pk = t.semantic_object_pk
                   ORDER BY d.semantic_object_definition_pk DESC) b
               ORDER BY t.score DESC, t.capability_id
               FOR JSON PATH), N'[]')) AS candidates
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER
) AS value;
