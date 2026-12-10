-- The coding agent's reads of the estate database for read-code-into-circuit (features/coding-agent-code.feature),
-- sent through the declared sql-database-reader on sfx-estate-database by tools/build-agent-catalog.py. Each read is the
-- text from its `-- read: <name>` line to the next. Full-line comments are not sent. Read-only.

-- read: read-code-file
-- A code file the person attached, as read-code-into-circuit reads it before its own language's parser does
-- (authoring SLA SRC-01): its content arrives as base64, with its name and the language its name gives. The answer is
-- the SHA-256 and size of the bytes it decodes to, their text as UTF-8 with every line ending LF, its line count, and
-- the parser its language's mapping authority (sidefx:authorities/<language>-syntax-mappings.v1) declares: the command
-- that parses it, and what that command is told of the file's kind by its extension, when the authority says so. A
-- language with no mapping authority declared answers MAPPINGS_NOT_DECLARED with nothing else. A content that is not
-- base64, or not UTF-8 text, answers its status with nothing else. A request the command refused sends its fault and no
-- content, and its fault is the status answered.
SET NOCOUNT ON;
DECLARE @fault nvarchar(80), @language nvarchar(20), @name nvarchar(260), @content varchar(max);
SELECT @fault = fault, @language = language, @name = name, @content = content
FROM OPENJSON(@input) WITH (fault nvarchar(80) '$.fault', language nvarchar(20) '$.language', name nvarchar(260) '$.name',
                           content varchar(max) '$.content');
IF @fault IS NOT NULL
BEGIN
    SELECT (SELECT @fault AS status FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;
-- Bytes are read as UTF-8 by converting them into a column of a UTF-8 collation: converted in an expression and then
-- collated, they would be read in the database's own code page first, and every character past ASCII would change.
DECLARE @utf8 TABLE (k tinyint PRIMARY KEY, v varchar(max) COLLATE Latin1_General_100_BIN2_UTF8);
DECLARE @e bigint = (SELECT estate_model_pk FROM source.current_model WHERE singleton_id = 1);
DECLARE @mappings nvarchar(200) = CONCAT(@language, N'-syntax-mappings.v1');
INSERT @utf8 (k, v)
SELECT TOP (1) 1, co.content_bytes
FROM model.semantic_object o
JOIN model.identity_namespace ns ON ns.namespace_pk = o.namespace_pk
JOIN model.semantic_object_definition d ON d.semantic_object_pk = o.semantic_object_pk
JOIN model.estate_definition ed ON ed.semantic_object_definition_pk = d.semantic_object_definition_pk AND ed.estate_model_pk = @e
JOIN source.content_object co ON co.content_object_pk = d.canonical_content_pk
WHERE o.object_kind = 'AUTHORITY' AND ns.namespace_id = N'sidefx:authorities' AND o.declared_id = @mappings
ORDER BY d.semantic_object_definition_pk DESC;
DECLARE @parser nvarchar(max) = (SELECT JSON_QUERY(CONVERT(nvarchar(max), v), N'$.semantics.parser') FROM @utf8 WHERE k = 1);
IF @parser IS NULL OR JSON_VALUE(@parser, N'$.capability') IS NULL
BEGIN
    SELECT (SELECT N'MAPPINGS_NOT_DECLARED' AS status, @language AS language, @mappings AS mappings
            FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;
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
INSERT @utf8 (k, v) VALUES (2, @bytes);
DECLARE @text nvarchar(max) = (SELECT CONVERT(nvarchar(max), v) FROM @utf8 WHERE k = 2);
SET @text = REPLACE(REPLACE(@text, NCHAR(13) + NCHAR(10), NCHAR(10)), NCHAR(13), NCHAR(10));
IF @text IS NULL OR CHARINDEX(NCHAR(65533), @text) > 0 OR CHARINDEX(NCHAR(0), @text) > 0
BEGIN
    SELECT (SELECT N'NOT_TEXT' AS status, @digest AS digest, @size AS size FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;
-- A last newline ends the file's last line; it opens no line of its own.
DECLARE @count int = LEN(@text + N'x') - LEN(REPLACE(@text, NCHAR(10), N'') + N'x') + 1;
IF RIGHT(@text, 1) = NCHAR(10) AND @count > 1 SET @count -= 1;
-- What the parser is told of the file's kind, by its extension, when its authority names the member that says it.
DECLARE @extension nvarchar(40) = CASE WHEN CHARINDEX(N'.', @name) > 0 THEN LOWER(RIGHT(@name, CHARINDEX(N'.', REVERSE(@name)) - 1)) END;
DECLARE @kindField nvarchar(80) = JSON_VALUE(@parser, N'$.kindField');
DECLARE @kind nvarchar(20) = CASE WHEN @extension IS NOT NULL AND @extension NOT LIKE N'%[^a-z0-9]%'
                                  THEN JSON_VALUE(@parser, N'$.extensions."' + @extension + N'"') END;
DECLARE @request nvarchar(max) = N'{}';
IF @kindField IS NOT NULL AND @kindField NOT LIKE N'%[^A-Za-z0-9_]%' AND TRY_CONVERT(int, @kind) IS NOT NULL
    SET @request = JSON_MODIFY(@request, N'$.' + @kindField, TRY_CONVERT(int, @kind));
SELECT (
    SELECT N'READ' AS status, @digest AS digest, @size AS size, @count AS lineCount, @text AS [text],
           JSON_VALUE(@parser, N'$.capability') AS [parser.capability], JSON_VALUE(@parser, N'$.revision') AS [parser.revision],
           JSON_QUERY(@request) AS [parser.request], @mappings AS mappings
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER
) AS value;

-- read: observe-source
-- A source file read into declarations by its language's mechanics (authoring SLA, Source into declarations, SRC-01
-- to SRC-07): the syntax tree the file's own parser answered (parse-<language>-syntax), read by the language's mapping
-- authority (sidefx:authorities/<language>-syntax-mappings.v1) into a source observation and a derived reading.
-- Nothing here knows a language: the authority names the tree's node form, the node types and child fields of each
-- observed construct, the names its runtime provides and how an import is named as a DEPENDENCY. Every element answered
-- says how it was made: its node, its type and its span, under the parser's and the authority's revisions.
-- The input: {language, name, digest, content, syntax}: the file as the person sent it (base64), the digest they named,
-- and the tree its parser answered for its text. The answer carries the text, its lines numbered from 1, and the typed
-- questions a model is asked about the reading (sidefx:authorities/source-reading-questions.v1), when declared.
-- Read-only.
SET NOCOUNT ON;
DECLARE @language nvarchar(20), @name nvarchar(260), @digest varchar(80), @text nvarchar(max), @syntax nvarchar(max),
        @content varchar(max);
SELECT @language = language, @name = name, @digest = digest, @text = [text], @syntax = syntax, @content = content
FROM OPENJSON(@input) WITH (language nvarchar(20) '$.language', name nvarchar(260) '$.name', digest varchar(80) '$.digest',
                           [text] nvarchar(max) '$.text', syntax nvarchar(max) '$.syntax' AS JSON, content varchar(max) '$.content');
-- The file's text, as read-code-file reads it for its parser: the bytes the base64 decodes to, when their SHA-256 is the
-- digest named, as UTF-8 without a byte order mark, every line ending as LF. Bytes are read as UTF-8 by converting them
-- into a column of a UTF-8 collation: converted in an expression and then collated, they would be read in the
-- database's own code page first, and every character past ASCII would change.
DECLARE @utf8 TABLE (k tinyint PRIMARY KEY, v varchar(max) COLLATE Latin1_General_100_BIN2_UTF8);
IF @content IS NOT NULL
BEGIN
    DECLARE @bytes varbinary(max) = NULL;
    BEGIN TRY
        IF LEN(@content) > 0 AND @content NOT LIKE '%[^A-Za-z0-9+/=]%'
            SET @bytes = CAST(N'' AS xml).value('xs:base64Binary(sql:variable("@content"))', 'varbinary(max)');
    END TRY
    BEGIN CATCH
        SET @bytes = NULL;
    END CATCH;
    SET @text = NULL;
    IF @bytes IS NOT NULL AND 'sha256:' + LOWER(CONVERT(varchar(64), HASHBYTES('SHA2_256', @bytes), 2)) = @digest
    BEGIN
        IF LEFT(@bytes, 3) = 0xEFBBBF SET @bytes = SUBSTRING(@bytes, 4, DATALENGTH(@bytes));
        INSERT @utf8 (k, v) VALUES (1, @bytes);
        SET @text = (SELECT CONVERT(nvarchar(max), v) FROM @utf8 WHERE k = 1);
        SET @text = REPLACE(REPLACE(@text, NCHAR(13) + NCHAR(10), NCHAR(10)), NCHAR(13), NCHAR(10));
    END;
END;
DECLARE @e bigint = (SELECT estate_model_pk FROM source.current_model WHERE singleton_id = 1);
DECLARE @authorityId nvarchar(200) = CONCAT(@language, N'-syntax-mappings.v1');
DECLARE @auth nvarchar(max), @authDigest varchar(80);
-- The language's mapping authority (2), and the typed questions a model is asked about a reading of source (3, SRC-05):
-- what is left to name, never structure.
INSERT @utf8 (k, v)
SELECT x.k, x.content_bytes
FROM (VALUES (CONVERT(tinyint, 2), @authorityId), (CONVERT(tinyint, 3), N'source-reading-questions.v1')) a (k, id)
CROSS APPLY (
    SELECT TOP (1) a.k, co.content_bytes, d.definition_digest
    FROM model.semantic_object o
    JOIN model.identity_namespace ns ON ns.namespace_pk = o.namespace_pk
    JOIN model.semantic_object_definition d ON d.semantic_object_pk = o.semantic_object_pk
    JOIN model.estate_definition ed ON ed.semantic_object_definition_pk = d.semantic_object_definition_pk AND ed.estate_model_pk = @e
    JOIN source.content_object co ON co.content_object_pk = d.canonical_content_pk
    WHERE o.object_kind = 'AUTHORITY' AND ns.namespace_id = N'sidefx:authorities' AND o.declared_id = a.id
    ORDER BY d.semantic_object_definition_pk DESC) x;
SELECT @auth = JSON_QUERY(CONVERT(nvarchar(max), v), N'$.semantics') FROM @utf8 WHERE k = 2;
SET @authDigest = (
    SELECT TOP (1) 'sha256:' + LOWER(CONVERT(varchar(64), d.definition_digest, 2))
    FROM model.semantic_object o
    JOIN model.identity_namespace ns ON ns.namespace_pk = o.namespace_pk
    JOIN model.semantic_object_definition d ON d.semantic_object_pk = o.semantic_object_pk
    JOIN model.estate_definition ed ON ed.semantic_object_definition_pk = d.semantic_object_definition_pk AND ed.estate_model_pk = @e
    WHERE o.object_kind = 'AUTHORITY' AND ns.namespace_id = N'sidefx:authorities' AND o.declared_id = @authorityId
    ORDER BY d.semantic_object_definition_pk DESC);
DECLARE @questions nvarchar(max) = (SELECT JSON_QUERY(CONVERT(nvarchar(max), v), N'$.semantics') FROM @utf8 WHERE k = 3);
IF @auth IS NULL OR ISJSON(@syntax) = 0 OR @text IS NULL
BEGIN
    SELECT (SELECT CASE WHEN @auth IS NULL THEN N'MAPPINGS_NOT_DECLARED' WHEN @text IS NULL THEN N'TEXT_UNREAD' ELSE N'SYNTAX_UNREAD' END AS status,
                   @language AS language, @authorityId AS mappings FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) AS value;
    RETURN;
END;

-- The node form ---------------------------------------------------------------------------------------------------
DECLARE @form varchar(10) = JSON_VALUE(@auth, N'$.form.node'), @fp nvarchar(40) = JSON_VALUE(@auth, N'$.form.fields'),
        @pos varchar(10) = JSON_VALUE(@auth, N'$.form.positions');
DECLARE @tp nvarchar(80) = N'$.' + ISNULL(JSON_VALUE(@auth, N'$.form.typeField'), N'kind'),
        @sp nvarchar(80) = @fp + N'.' + JSON_VALUE(@auth, N'$.form.start'), @ep nvarchar(80) = @fp + N'.' + JSON_VALUE(@auth, N'$.form.end'),
        @scp nvarchar(80) = @fp + N'.' + ISNULL(JSON_VALUE(@auth, N'$.form.startColumn'), N'_'),
        @ecp nvarchar(80) = @fp + N'.' + ISNULL(JSON_VALUE(@auth, N'$.form.endColumn'), N'_');
DROP TABLE IF EXISTS #types, #ignore, #leaf, #kept, #n, #f, #c, #l, #fn, #pg, #pa, #dg, #im, #dl, #gl, #ca, #uses, #cr, #reach, #st, #k, #ar, #x, #up;
CREATE TABLE #types (k nvarchar(20) COLLATE DATABASE_DEFAULT PRIMARY KEY, t nvarchar(100) COLLATE DATABASE_DEFAULT NOT NULL);
INSERT #types SELECT [key], [value] FROM OPENJSON(@auth, N'$.form.types');
CREATE TABLE #ignore (f nvarchar(100) COLLATE DATABASE_DEFAULT PRIMARY KEY);
INSERT #ignore SELECT DISTINCT [value] FROM OPENJSON(@auth, N'$.form.ignore');
CREATE TABLE #leaf (t nvarchar(100) COLLATE DATABASE_DEFAULT PRIMARY KEY, p nvarchar(160) COLLATE DATABASE_DEFAULT NOT NULL);
INSERT #leaf SELECT [key], @fp + N'.' + [value] FROM OPENJSON(@auth, N'$.form.leaf');
CREATE TABLE #kept (t nvarchar(100) COLLATE DATABASE_DEFAULT PRIMARY KEY);
INSERT #kept SELECT DISTINCT [value] FROM OPENJSON(@auth, N'$.form.keep');
-- The authority's lists, read once each before they meet the tree: the literal and identifier node types, the fields
-- that are no reference, and the rules of each observed construct.
DECLARE @lt TABLE (t nvarchar(100) COLLATE DATABASE_DEFAULT PRIMARY KEY);
INSERT @lt SELECT DISTINCT value FROM OPENJSON(@auth, N'$.observe.literal');
DECLARE @it TABLE (t nvarchar(100) COLLATE DATABASE_DEFAULT PRIMARY KEY);
INSERT @it SELECT DISTINCT value FROM OPENJSON(@auth, N'$.form.identifier');
DECLARE @ex TABLE (t nvarchar(100) COLLATE DATABASE_DEFAULT NOT NULL, f nvarchar(100) COLLATE DATABASE_DEFAULT NOT NULL, PRIMARY KEY (t, f));
INSERT @ex SELECT DISTINCT type, field FROM OPENJSON(@auth, N'$.observe.reference.exclude') WITH (type nvarchar(100) '$[0]', field nvarchar(100) '$[1]')
WHERE type IS NOT NULL AND field IS NOT NULL;
DECLARE @rf TABLE (k int PRIMARY KEY, type nvarchar(100) COLLATE DATABASE_DEFAULT, nameChild nvarchar(100) COLLATE DATABASE_DEFAULT, nameSelf bit,
                   nameValue nvarchar(100), nameLiteral nvarchar(100), nameParent nvarchar(100) COLLATE DATABASE_DEFAULT,
                   nameParentChild nvarchar(100) COLLATE DATABASE_DEFAULT, isAsync bit, params nvarchar(max), defs nvarchar(max));
INSERT @rf SELECT CONVERT(int, f.[key]), r.* FROM OPENJSON(@auth, N'$.observe.function') f CROSS APPLY OPENJSON(f.value) WITH (
        type nvarchar(100) '$.type', nameChild nvarchar(100) '$.name.child', nameSelf bit '$.name.self',
        nameValue nvarchar(100) '$.name.value', nameLiteral nvarchar(100) '$.name.literal', nameParent nvarchar(100) '$.name.parent',
        nameParentChild nvarchar(100) '$.name.parentChild', isAsync bit '$.async',
        params nvarchar(max) '$.parameters' AS JSON, defs nvarchar(max) '$.defaults' AS JSON) r WHERE f.type = 5;
DECLARE @rd TABLE (k int PRIMARY KEY, type nvarchar(100) COLLATE DATABASE_DEFAULT, name nvarchar(100) COLLATE DATABASE_DEFAULT);
INSERT @rd SELECT CONVERT(int, d.[key]), r.type, r.name FROM OPENJSON(@auth, N'$.observe.declaration') d
CROSS APPLY OPENJSON(d.value) WITH (type nvarchar(100) '$.type', name nvarchar(100) '$.name') r WHERE d.type = 5;
DECLARE @rc TABLE (k int PRIMARY KEY, type nvarchar(100) COLLATE DATABASE_DEFAULT, callee nvarchar(100) COLLATE DATABASE_DEFAULT,
                   arguments nvarchar(100) COLLATE DATABASE_DEFAULT, isNew bit, keywords nvarchar(100) COLLATE DATABASE_DEFAULT,
                   keywordValue nvarchar(100) COLLATE DATABASE_DEFAULT);
INSERT @rc SELECT CONVERT(int, c.[key]), r.* FROM OPENJSON(@auth, N'$.observe.call') c CROSS APPLY OPENJSON(c.value) WITH (
        type nvarchar(100) '$.type', callee nvarchar(100) '$.callee', arguments nvarchar(100) '$.arguments', isNew bit '$.new',
        keywords nvarchar(100) '$.keywords', keywordValue nvarchar(100) '$.keywordValue') r WHERE c.type = 5;
DECLARE @rg TABLE (k int PRIMARY KEY, type nvarchar(100) COLLATE DATABASE_DEFAULT, condition nvarchar(100) COLLATE DATABASE_DEFAULT,
                   [then] nvarchar(100) COLLATE DATABASE_DEFAULT);
INSERT @rg SELECT CONVERT(int, g.[key]), r.* FROM OPENJSON(@auth, N'$.observe.guard') g CROSS APPLY OPENJSON(g.value) WITH (
        type nvarchar(100) '$.type', condition nvarchar(100) '$.condition', [then] nvarchar(100) '$.then') r WHERE g.type = 5;

-- 1. The tree, flat: each node with its parent, the field it is in, its type, its positions and its leaf text, level by
--    level from the root. A child is a field whose value is a node, or each node in a field whose value is a list.
CREATE TABLE #n (i int NOT NULL PRIMARY KEY, p int NULL, f nvarchar(100) COLLATE DATABASE_DEFAULT NULL, o int NOT NULL, d int NOT NULL,
                 t nvarchar(100) COLLATE DATABASE_DEFAULT NOT NULL, s int NULL, e int NULL, sl int NULL, sc int NULL, el int NULL, ec int NULL,
                 x nvarchar(max) COLLATE Latin1_General_100_BIN2 NULL, j nvarchar(max) NULL);
CREATE TABLE #f (i int NOT NULL PRIMARY KEY, j nvarchar(max) NOT NULL);
CREATE TABLE #c (i int NOT NULL PRIMARY KEY, p int NOT NULL, f nvarchar(100) COLLATE DATABASE_DEFAULT NOT NULL, o int NOT NULL,
                 t nvarchar(100) COLLATE DATABASE_DEFAULT NULL, j nvarchar(max) NOT NULL);
INSERT #f VALUES (0, @syntax);
INSERT #c (i, p, f, o, j) VALUES (0, -1, N'', 0, @syntax);
DECLARE @next int = 1, @d int = 0;
WHILE @d < 500
BEGIN
    UPDATE #c SET t = CASE WHEN @form = 'pair' THEN JSON_VALUE(j, N'$[0]')
                           ELSE ISNULL((SELECT ty.t FROM #types ty WHERE ty.k = JSON_VALUE(#c.j, @tp)), N'kind:' + JSON_VALUE(#c.j, @tp)) END;
    INSERT #n (i, p, f, o, d, t, s, e, sl, sc, el, ec, x, j)
    SELECT c.i, NULLIF(c.p, -1), NULLIF(c.f, N''), c.o, @d, c.t,
           CASE WHEN @pos = 'offset' THEN TRY_CONVERT(int, JSON_VALUE(c.j, @sp)) END,
           CASE WHEN @pos = 'offset' THEN TRY_CONVERT(int, JSON_VALUE(c.j, @ep)) END,
           CASE WHEN @pos = 'line' THEN TRY_CONVERT(int, JSON_VALUE(c.j, @sp)) END,
           CASE WHEN @pos = 'line' THEN TRY_CONVERT(int, JSON_VALUE(c.j, @scp)) END,
           CASE WHEN @pos = 'line' THEN TRY_CONVERT(int, JSON_VALUE(c.j, @ep)) END,
           CASE WHEN @pos = 'line' THEN TRY_CONVERT(int, JSON_VALUE(c.j, @ecp)) END,
           (SELECT JSON_VALUE(c.j, lf.p) FROM #leaf lf WHERE lf.t = c.t),
           CASE WHEN EXISTS (SELECT 1 FROM #kept k WHERE k.t = c.t) THEN c.j END
    FROM #c c;
    TRUNCATE TABLE #f;
    INSERT #f (i, j) SELECT i, j FROM #c;
    TRUNCATE TABLE #c;
    SET @d += 1;
    WITH kids AS (
        SELECT fr.i AS p, pr.[key] AS f, CASE WHEN pr.type IN (4, 5) THEN pr.value END AS v, pr.type AS jt
        FROM #f fr CROSS APPLY OPENJSON(fr.j, @fp) pr
        WHERE pr.type IN (4, 5) AND NOT EXISTS (SELECT 1 FROM #ignore g WHERE g.f = pr.[key] COLLATE DATABASE_DEFAULT)
    ), nodes AS (
        SELECT p, f, 0 AS o, v FROM kids
        WHERE (@form = 'object' AND jt = 5 AND JSON_VALUE(v, @tp) IS NOT NULL)
           OR (@form = 'pair' AND jt = 4 AND JSON_VALUE(v, N'$[0]') IS NOT NULL AND JSON_QUERY(v, N'$[1]') LIKE N'{%')
        UNION ALL
        SELECT k.p, k.f, CONVERT(int, el.[key]) + 1, el.value FROM kids k CROSS APPLY OPENJSON(CASE WHEN k.jt = 4 THEN k.v END) el
        WHERE k.jt = 4 AND NOT (@form = 'pair' AND JSON_VALUE(k.v, N'$[0]') IS NOT NULL)
          AND ((@form = 'object' AND el.type = 5 AND JSON_VALUE(CASE WHEN el.type = 5 THEN el.value END, @tp) IS NOT NULL)
            OR (@form = 'pair' AND el.type = 4 AND JSON_VALUE(CASE WHEN el.type = 4 THEN el.value END, N'$[0]') IS NOT NULL AND JSON_QUERY(CASE WHEN el.type = 4 THEN el.value END, N'$[1]') LIKE N'{%'))
    )
    INSERT #c (i, p, f, o, j)
    SELECT @next - 1 + ROW_NUMBER() OVER (ORDER BY p, f, o), p, f, o, v FROM nodes;
    IF @@ROWCOUNT = 0 BREAK;
    SET @next = (SELECT MAX(i) + 1 FROM #c);
END;
DROP TABLE #f; DROP TABLE #c;
CREATE INDEX n_p ON #n (p, f, o);
CREATE INDEX n_t ON #n (t);

-- 2. Lines, and every node's span as lines and columns (1-based lines, 0-based columns) and as 0-based offsets. An
--    offset form's start is its first token: the whitespace and comments before it are not the node's.
CREATE TABLE #l (n int NOT NULL PRIMARY KEY, s int NOT NULL, w int NOT NULL, line nvarchar(max) NULL);
INSERT #l (n, s, w, line) SELECT CONVERT(int, ordinal), 0, DATALENGTH(value) / 2, value FROM STRING_SPLIT(@text, NCHAR(10), 1);
WITH r AS (SELECT n, SUM(w + 1) OVER (ORDER BY n ROWS UNBOUNDED PRECEDING) - (w + 1) AS s FROM #l)
UPDATE l SET s = r.s FROM #l l JOIN r ON r.n = l.n;
CREATE INDEX l_s ON #l (s);
DECLARE @size int = DATALENGTH(@text) / 2;
DECLARE @ws nvarchar(20) = NCHAR(32) + NCHAR(9) + NCHAR(10) + NCHAR(13) + NCHAR(11) + NCHAR(12) + NCHAR(160) + NCHAR(65279);
DECLARE @notws nvarchar(40) = N'%[^' + @ws + N']%';
-- What a position given as an offset may start on before its node: white space, and the comments the authority names
-- (a line comment to its line's end, a block comment to its close, and a first-line one only at the file's start).
DECLARE @lineOpen TABLE (o nvarchar(8) COLLATE Latin1_General_100_BIN2 NOT NULL, fl bit NOT NULL);
INSERT @lineOpen SELECT [value], 0 FROM OPENJSON(@auth, N'$.form.trivia.line') WHERE LEN([value]) > 0;
INSERT @lineOpen SELECT [value], 1 FROM OPENJSON(@auth, N'$.form.trivia.first') WHERE LEN([value]) > 0;
DECLARE @blockOpen TABLE (o nvarchar(8) COLLATE Latin1_General_100_BIN2 NOT NULL, c nvarchar(8) COLLATE Latin1_General_100_BIN2 NOT NULL);
INSERT @blockOpen SELECT JSON_VALUE(b.value, N'$[0]'), JSON_VALUE(b.value, N'$[1]') FROM OPENJSON(@auth, N'$.form.trivia.block') b
WHERE b.type = 4 AND LEN(JSON_VALUE(b.value, N'$[0]')) > 0 AND LEN(JSON_VALUE(b.value, N'$[1]')) > 0;
IF @pos = 'offset'
BEGIN
    DECLARE @moved int = 1, @pass int = 0;
    WHILE @moved > 0 AND @pass < 200
    BEGIN
        SET @pass += 1;
        UPDATE n SET s = CASE
                WHEN CHARINDEX(q.c1, @ws COLLATE Latin1_General_100_BIN2) > 0
                    THEN n.s + ISNULL(NULLIF(PATINDEX(@notws COLLATE Latin1_General_100_BIN2, SUBSTRING(@text, n.s + 1, 400)), 0) - 1, 400)
                WHEN lo.o IS NOT NULL THEN ISNULL(NULLIF(CHARINDEX(NCHAR(10), @text, n.s + 1), 0), @size)
                WHEN bo.c IS NOT NULL THEN ISNULL(NULLIF(CHARINDEX(bo.c, @text, n.s + LEN(bo.o) + 1), 0) + LEN(bo.c) - 1, @size)
                ELSE n.s END
        FROM #n n CROSS APPLY (SELECT SUBSTRING(@text, n.s + 1, 1) AS c1) q
        OUTER APPLY (SELECT TOP (1) l.o FROM @lineOpen l WHERE SUBSTRING(@text, n.s + 1, LEN(l.o)) = l.o AND (l.fl = 0 OR n.s = 0) ORDER BY LEN(l.o) DESC) lo
        OUTER APPLY (SELECT TOP (1) b.o, b.c FROM @blockOpen b WHERE SUBSTRING(@text, n.s + 1, LEN(b.o)) = b.o ORDER BY LEN(b.o) DESC) bo
        WHERE n.s IS NOT NULL AND n.e IS NOT NULL AND n.s < n.e
          AND (CHARINDEX(q.c1, @ws COLLATE Latin1_General_100_BIN2) > 0 OR lo.o IS NOT NULL OR bo.o IS NOT NULL);
        SET @moved = @@ROWCOUNT;
    END;
    UPDATE n SET s = CASE WHEN n.s > n.e THEN n.e ELSE n.s END FROM #n n WHERE n.s IS NOT NULL;
    UPDATE n SET sl = a.n, sc = n.s - a.s, el = b.n, ec = n.e - b.s
    FROM #n n
    CROSS APPLY (SELECT TOP (1) l.n, l.s FROM #l l WHERE l.s <= n.s ORDER BY l.s DESC) a
    CROSS APPLY (SELECT TOP (1) l.n, l.s FROM #l l WHERE l.s <= CASE WHEN n.e > n.s THEN n.e - 1 ELSE n.s END ORDER BY l.s DESC) b
    WHERE n.s IS NOT NULL AND n.e IS NOT NULL;
END
ELSE
    UPDATE n SET s = a.s + n.sc, e = b.s + n.ec
    FROM #n n JOIN #l a ON a.n = n.sl JOIN #l b ON b.n = n.el
    WHERE n.sl IS NOT NULL AND n.el IS NOT NULL AND n.sc IS NOT NULL AND n.ec IS NOT NULL;
CREATE INDEX n_s ON #n (s, e);

-- The child of node @i down a path of fields (the first by position at each step), and a node's own text.
-- (Paths are at most three fields deep in every authority.)

-- 3. Functions: by the authority's rules, each with its name, whether it is exported, async, and its span.
CREATE TABLE #fn (i int NOT NULL PRIMARY KEY, name nvarchar(400) COLLATE Latin1_General_100_BIN2 NULL, exported bit NOT NULL DEFAULT 0,
                  async bit NOT NULL DEFAULT 0, s int NULL, e int NULL, sl int NULL, el int NULL, params nvarchar(max) NULL,
                  defs nvarchar(max) NULL, depth int NOT NULL DEFAULT 0, tf int NULL);
-- The function nodes by their rule first, as keys only: a join that carried the nodes' and rules' text through a hash
-- and a sort waited on a memory grant sized for that text (a minute, idle, in a small database).
CREATE TABLE #fk (i int NOT NULL PRIMARY KEY, k int NOT NULL);
INSERT #fk (i, k) SELECT n.i, r.k FROM @rf r JOIN #n n ON n.t = r.type;
INSERT #fn (i, name, async, s, e, sl, el, params, defs)
SELECT n.i,
       COALESCE(r.nameLiteral COLLATE Latin1_General_100_BIN2, CASE WHEN r.nameSelf = 1 THEN n.x END, cn.x, CASE WHEN r.nameValue IS NOT NULL THEN JSON_VALUE(n.j, @fp + N'.' + r.nameValue) END, pn.x),
       ISNULL(r.isAsync, 0), n.s, n.e, n.sl, n.el, r.params, r.defs
FROM #fk fk
JOIN #n n ON n.i = fk.i
JOIN @rf r ON r.k = fk.k
OUTER APPLY (SELECT TOP (1) c.x FROM #n c WHERE c.p = n.i AND c.f = r.nameChild ORDER BY c.o) cn
OUTER APPLY (SELECT TOP (1) c.x FROM #n pp JOIN #n c ON c.p = pp.i AND c.f = r.nameParentChild
             WHERE pp.i = n.p AND pp.t = r.nameParent ORDER BY c.o) pn;
UPDATE f SET depth = (SELECT COUNT(*) FROM #fn o WHERE o.i <> f.i AND o.s <= f.s AND o.e >= f.e) FROM #fn f;
UPDATE f SET tf = (SELECT TOP (1) o.i FROM #fn o WHERE o.depth = 0 AND o.s <= f.s AND o.e >= f.e ORDER BY o.s, o.i) FROM #fn f;
-- Exported: by a modifier on the function, or on the declaration it is the value of, through the declared types; by
-- an export specifier naming it; or, where the language exports by position, at the top level and not private.
DECLARE @exportModifier nvarchar(100) = JSON_VALUE(@auth, N'$.observe.export.modifier'),
        @exportSpecifier nvarchar(100) = JSON_VALUE(@auth, N'$.observe.export.specifier'),
        @exportTop bit = ISNULL(TRY_CONVERT(bit, JSON_VALUE(@auth, N'$.observe.export.topLevel')), 0),
        @private nvarchar(10) = JSON_VALUE(@auth, N'$.observe.export.private'),
        @asyncModifier nvarchar(100) = JSON_VALUE(@auth, N'$.observe.async.modifier');
CREATE TABLE #through (t nvarchar(100) COLLATE DATABASE_DEFAULT PRIMARY KEY);
INSERT #through SELECT DISTINCT [value] FROM OPENJSON(@auth, N'$.observe.export.through');
UPDATE f SET exported = 1
FROM #fn f JOIN #n n ON n.i = f.i
LEFT JOIN #n a1 ON a1.i = n.p AND a1.t IN (SELECT t FROM #through)
LEFT JOIN #n a2 ON a2.i = a1.p AND a2.t IN (SELECT t FROM #through)
LEFT JOIN #n a3 ON a3.i = a2.p AND a3.t IN (SELECT t FROM #through)
WHERE (@exportModifier IS NOT NULL AND EXISTS (SELECT 1 FROM #n m WHERE m.p IN (n.i, a1.i, a2.i, a3.i) AND m.t = @exportModifier))
   OR (@exportSpecifier IS NOT NULL AND f.name IS NOT NULL AND f.depth = 0
       AND EXISTS (SELECT 1 FROM #n sp JOIN #n nm ON nm.p = sp.i WHERE sp.t = @exportSpecifier AND nm.x = f.name))
   OR (@exportTop = 1 AND f.depth = 0 AND n.p = 0 AND f.name IS NOT NULL AND (@private IS NULL OR LEFT(f.name, LEN(@private)) <> @private));
IF @asyncModifier IS NOT NULL
    UPDATE f SET async = 1 FROM #fn f WHERE EXISTS (SELECT 1 FROM #n m WHERE m.p = f.i AND m.t = @asyncModifier);

-- 4. Parameters: each group the function's rule names (a path of one or two fields to a list or to one parameter), in
--    order, each parameter with its name, its default's text, and whether it gathers the rest or is given by name. A
--    defaults list holds the defaults of the last parameters of its groups, in order (right), or one per parameter
--    by position, none where it has none (each).
CREATE TABLE #pa (fn int NOT NULL, ord int NOT NULL, i int NOT NULL, g int NOT NULL, go int NOT NULL,
                  name nvarchar(400) COLLATE Latin1_General_100_BIN2 NULL, dflt nvarchar(max) NULL, s int NULL, e int NULL,
                  sl int NULL, el int NULL, rest bit NOT NULL DEFAULT 0, keyword bit NOT NULL DEFAULT 0, type varchar(20) NULL,
                  seam bit NOT NULL DEFAULT 0, given bit NOT NULL DEFAULT 0, dt nvarchar(100) COLLATE DATABASE_DEFAULT NULL,
                  PRIMARY KEY (fn, ord));
DECLARE @pChild nvarchar(100) = JSON_VALUE(@auth, N'$.observe.parameter.name.child'),
        @pSelf bit = ISNULL(TRY_CONVERT(bit, JSON_VALUE(@auth, N'$.observe.parameter.name.self')), 0),
        @pDefault nvarchar(100) = JSON_VALUE(@auth, N'$.observe.parameter.default'),
        @pAnnotation nvarchar(100) = JSON_VALUE(@auth, N'$.observe.parameter.annotation');
CREATE TABLE #pg (fn int NOT NULL, g int NOT NULL, f0 nvarchar(100) COLLATE DATABASE_DEFAULT NULL,
                  f1 nvarchar(100) COLLATE DATABASE_DEFAULT NULL, rest bit NOT NULL, keyword bit NOT NULL);
INSERT #pg SELECT f.i, CONVERT(int, gp.[key]), JSON_VALUE(v.j, N'$.path[0]'), JSON_VALUE(v.j, N'$.path[1]'),
                  ISNULL(TRY_CONVERT(bit, JSON_VALUE(v.j, N'$.rest')), 0), ISNULL(TRY_CONVERT(bit, JSON_VALUE(v.j, N'$.keyword')), 0)
FROM #fn f CROSS APPLY OPENJSON(f.params) gp CROSS APPLY (SELECT CASE WHEN gp.type = 5 THEN gp.value END AS j) v
WHERE gp.type = 5;
INSERT #pa (fn, ord, i, g, go, name, dflt, s, e, sl, el, rest, keyword, type, dt)
SELECT g.fn, ROW_NUMBER() OVER (PARTITION BY g.fn ORDER BY g.g, pr.o, pr.i), pr.i, g.g, pr.o,
       COALESCE(CASE WHEN @pSelf = 1 THEN pr.x END, nm.x, SUBSTRING(@text, nm.s + 1, nm.e - nm.s)),
       SUBSTRING(@text, df.s + 1, df.e - df.s), pr.s, pr.e, pr.sl, pr.el, g.rest, g.keyword,
       -- the type its annotation names, by the annotation's node type or its own name
       COALESCE(CASE WHEN an.t NOT LIKE N'%[^A-Za-z0-9_]%' THEN JSON_VALUE(@auth, N'$.observe.parameter.types."' + an.t + N'"') END,
                CASE WHEN an.x NOT LIKE N'%[^A-Za-z0-9_]%' THEN JSON_VALUE(@auth, N'$.observe.parameter.types."' + an.x + N'"') END),
       df.t
FROM #pg g
OUTER APPLY (SELECT TOP (1) c.i FROM #n c WHERE c.p = g.fn AND c.f = g.f0 AND g.f1 IS NOT NULL ORDER BY c.o) mid
JOIN #n pr ON (g.f1 IS NULL AND pr.p = g.fn AND pr.f = g.f0) OR (g.f1 IS NOT NULL AND pr.p = mid.i AND pr.f = g.f1)
OUTER APPLY (SELECT TOP (1) c.x, c.s, c.e FROM #n c WHERE c.p = pr.i AND c.f = @pChild ORDER BY c.o) nm
OUTER APPLY (SELECT TOP (1) c.s, c.e, c.t FROM #n c WHERE c.p = pr.i AND c.f = @pDefault ORDER BY c.o) df
OUTER APPLY (SELECT TOP (1) c.t, c.x FROM #n c WHERE c.p = pr.i AND c.f = @pAnnotation ORDER BY c.o) an;
CREATE TABLE #dg (fn int NOT NULL, k int NOT NULL, f0 nvarchar(100) COLLATE DATABASE_DEFAULT NULL,
                  f1 nvarchar(100) COLLATE DATABASE_DEFAULT NULL, align varchar(10) NULL, groups nvarchar(max) NULL);
INSERT #dg SELECT f.i, CONVERT(int, dd.[key]), JSON_VALUE(v.j, N'$.path[0]'), JSON_VALUE(v.j, N'$.path[1]'), JSON_VALUE(v.j, N'$.align'),
                  JSON_QUERY(v.j, N'$.groups')
FROM #fn f CROSS APPLY OPENJSON(f.defs) dd CROSS APPLY (SELECT CASE WHEN dd.type = 5 THEN dd.value END AS j) v
WHERE dd.type = 5;
WITH dv AS (
    SELECT dg.fn, dg.k, c.o, c.s, c.e, c.t, ROW_NUMBER() OVER (PARTITION BY dg.fn, dg.k ORDER BY c.o) AS rk,
           COUNT(*) OVER (PARTITION BY dg.fn, dg.k) AS nd
    FROM #dg dg
    OUTER APPLY (SELECT TOP (1) m.i FROM #n m WHERE m.p = dg.fn AND m.f = dg.f0 AND dg.f1 IS NOT NULL ORDER BY m.o) mid
    JOIN #n c ON (dg.f1 IS NULL AND c.p = dg.fn AND c.f = dg.f0) OR (dg.f1 IS NOT NULL AND c.p = mid.i AND c.f = dg.f1)
), pv AS (
    SELECT dg.fn, dg.k, dg.align, pa.ord, pa.go, ROW_NUMBER() OVER (PARTITION BY dg.fn, dg.k ORDER BY pa.ord) AS rk,
           COUNT(*) OVER (PARTITION BY dg.fn, dg.k) AS np
    FROM #dg dg JOIN #pa pa ON pa.fn = dg.fn AND pa.g IN (SELECT TRY_CONVERT(int, value) FROM OPENJSON(dg.groups))
)
UPDATE pa SET dflt = SUBSTRING(@text, dv.s + 1, dv.e - dv.s), dt = dv.t
FROM #pa pa JOIN pv ON pv.fn = pa.fn AND pv.ord = pa.ord
JOIN dv ON dv.fn = pv.fn AND dv.k = pv.k
       AND ((pv.align = 'right' AND dv.rk = pv.rk - (pv.np - dv.nd)) OR (pv.align = 'each' AND dv.o = pv.go));
-- A seam: a parameter whose default is a function of the file, so the calls it carries are that function's, steps. It
-- and a parameter that gathers the rest are not given; every other named parameter is.
UPDATE p SET seam = 1 FROM #pa p WHERE EXISTS (SELECT 1 FROM #fn f WHERE f.depth = 0 AND f.name = LTRIM(RTRIM(p.dflt)) COLLATE Latin1_General_100_BIN2);
UPDATE #pa SET given = 1 WHERE seam = 0 AND rest = 0 AND name LIKE N'[A-Za-z_]%' AND name NOT LIKE N'%[^A-Za-z0-9_]%';

-- 5. Imports: each binding an import makes, the module it names, and the name it imports.
CREATE TABLE #im (i int NOT NULL, local nvarchar(400) COLLATE Latin1_General_100_BIN2 NOT NULL, module nvarchar(800) COLLATE Latin1_General_100_BIN2 NOT NULL,
                  imported nvarchar(400) COLLATE Latin1_General_100_BIN2 NULL, s int NULL, e int NULL, sl int NULL, el int NULL);
DECLARE @r TABLE (type nvarchar(100), moduleChild nvarchar(100), moduleSelf bit, moduleValue nvarchar(100), level nvarchar(100),
                  dft0 nvarchar(100), dft1 nvarchar(100), nam0 nvarchar(100), nam1 nvarchar(100), nam2 nvarchar(100),
                  namedLocal nvarchar(100), namedImported nvarchar(100), ns0 nvarchar(100), ns1 nvarchar(100), ns2 nvarchar(100),
                  names nvarchar(100), local nvarchar(100), imported nvarchar(100), levelMark nvarchar(8) COLLATE Latin1_General_100_BIN2, localUntil nvarchar(8) COLLATE Latin1_General_100_BIN2);
INSERT @r SELECT * FROM OPENJSON(@auth, N'$.observe.import') WITH (
    type nvarchar(100) '$.type', moduleChild nvarchar(100) '$.module.child', moduleSelf bit '$.module.self',
    moduleValue nvarchar(100) '$.module.value', level nvarchar(100) '$.level',
    dft0 nvarchar(100) '$.default[0]', dft1 nvarchar(100) '$.default[1]',
    nam0 nvarchar(100) '$.named[0]', nam1 nvarchar(100) '$.named[1]', nam2 nvarchar(100) '$.named[2]',
    namedLocal nvarchar(100) '$.namedLocal', namedImported nvarchar(100) '$.namedImported',
    ns0 nvarchar(100) '$.namespace[0]', ns1 nvarchar(100) '$.namespace[1]', ns2 nvarchar(100) '$.namespace[2]',
    names nvarchar(100) '$.names', local nvarchar(100) '$.local', imported nvarchar(100) '$.imported',
    levelMark nvarchar(8) '$.levelMark', localUntil nvarchar(8) '$.localUntil');
-- An import whose module is a child or the node's own text (a declaration that names its bindings in children); its
-- level, where the authority names one, is written before the module as that many of the language's level marks.
WITH decl AS (
    SELECT n.i, n.s, n.e, n.sl, n.el, r.*,
           COALESCE(CASE WHEN r.moduleSelf = 1 THEN ISNULL(n.x, N'') END, mc.x) AS module,
           ISNULL(TRY_CONVERT(int, CASE WHEN r.level IS NOT NULL THEN JSON_VALUE(n.j, @fp + N'.' + r.level) END), 0) AS lvl
    FROM @r r JOIN #n n ON n.t = r.type COLLATE DATABASE_DEFAULT
    OUTER APPLY (SELECT TOP (1) c.x FROM #n c WHERE c.p = n.i AND c.f = r.moduleChild COLLATE DATABASE_DEFAULT ORDER BY c.o) mc
)
INSERT #im (i, local, module, imported, s, e, sl, el)
SELECT d.i, b.local, REPLICATE(ISNULL(d.levelMark, N''), d.lvl) + ISNULL(d.module, N''), b.imported, d.s, d.e, d.sl, d.el
FROM decl d
CROSS APPLY (
    -- default: the node at the default path
    SELECT x2.x AS local, N'default' AS imported FROM #n x1 JOIN #n x2 ON x2.p = x1.i AND x2.f = d.dft1
    WHERE d.dft0 IS NOT NULL AND x1.p = d.i AND x1.f = d.dft0 AND x2.x IS NOT NULL
    UNION ALL
    -- named: each node in the list at the named path
    SELECT ln.x, ISNULL(im.x, ln.x) FROM #n x1 JOIN #n x2 ON x2.p = x1.i AND x2.f = d.nam1 JOIN #n x3 ON x3.p = x2.i AND x3.f = d.nam2
    OUTER APPLY (SELECT TOP (1) c.x FROM #n c WHERE c.p = x3.i AND c.f = d.namedLocal ORDER BY c.o) ln
    OUTER APPLY (SELECT TOP (1) c.x FROM #n c WHERE c.p = x3.i AND c.f = d.namedImported ORDER BY c.o) im
    WHERE d.nam0 IS NOT NULL AND x1.p = d.i AND x1.f = d.nam0 AND ln.x IS NOT NULL
    UNION ALL
    -- namespace: the node at the namespace path
    SELECT x3.x, N'*' FROM #n x1 JOIN #n x2 ON x2.p = x1.i AND x2.f = d.ns1 JOIN #n x3 ON x3.p = x2.i AND x3.f = d.ns2
    WHERE d.ns0 IS NOT NULL AND x1.p = d.i AND x1.f = d.ns0 AND x3.x IS NOT NULL AND x3.t IN (SELECT t FROM @it)
    UNION ALL
    -- names: each node in the names list, its local name the local field, else its imported name up to the mark the
    -- authority says a name binds until (import a.b binds a), else the whole name
    SELECT COALESCE(CASE WHEN d.local IS NOT NULL THEN JSON_VALUE(a.j, @fp + N'.' + d.local) END,
                    CASE WHEN LEN(d.localUntil) > 0 THEN LEFT(a.x, CHARINDEX(d.localUntil, a.x + d.localUntil) - 1) ELSE a.x END),
           ISNULL(CASE WHEN d.imported IS NOT NULL THEN JSON_VALUE(a.j, @fp + N'.' + d.imported) END, a.x)
    FROM #n a WHERE d.names IS NOT NULL AND a.p = d.i AND a.f = d.names
) b
WHERE d.module IS NOT NULL OR d.moduleValue IS NOT NULL;
-- An import whose module is each name (import a.b): the module is the name itself.
UPDATE m SET module = m.imported, imported = N'*'
FROM #im m JOIN #n n ON n.i = m.i JOIN @r r ON r.type = n.t COLLATE DATABASE_DEFAULT
WHERE r.moduleValue IS NOT NULL AND m.module = N'';

-- 6. Local declarations: the names the file declares itself.
CREATE TABLE #dl (name nvarchar(400) COLLATE Latin1_General_100_BIN2 NOT NULL PRIMARY KEY);
INSERT #dl SELECT DISTINCT v.name FROM (
    SELECT COALESCE(c.x, CASE WHEN r.name IS NULL THEN n.x END) AS name
    FROM @rd r
    JOIN #n n ON n.t = r.type
    LEFT JOIN #n c ON c.p = n.i AND c.f = r.name
    UNION SELECT name FROM #fn) v
WHERE v.name IS NOT NULL AND LEN(v.name) BETWEEN 1 AND 400;

-- 7. The runtime's names, by what reaching them does.
CREATE TABLE #gl (name nvarchar(200) COLLATE Latin1_General_100_BIN2 NOT NULL PRIMARY KEY, kind nvarchar(40) COLLATE DATABASE_DEFAULT NOT NULL);
-- (a name the authority lists under two kinds is the first kind's by name)
DECLARE @globals nvarchar(max) = JSON_QUERY(@auth, N'$.globals');
INSERT #gl SELECT CONVERT(nvarchar(200), g.value), MIN(k.[key]) FROM OPENJSON(@globals) k CROSS APPLY OPENJSON(k.value) g
WHERE k.type = 4 GROUP BY CONVERT(nvarchar(200), g.value);

-- 8. Calls: each call and construction, its callee as written, the name it starts from, what that name is bound to,
--    and the function it is made in.
CREATE TABLE #ca (i int NOT NULL PRIMARY KEY, fn int NULL, callee nvarchar(800) COLLATE Latin1_General_100_BIN2 NULL,
                  root nvarchar(400) COLLATE Latin1_General_100_BIN2 NULL, isNew bit NOT NULL, args int NOT NULL, arg0 nvarchar(max) NULL,
                  binding varchar(20) NULL, module nvarchar(800) COLLATE Latin1_General_100_BIN2 NULL, imported nvarchar(400) COLLATE Latin1_General_100_BIN2 NULL,
                  kind nvarchar(40) COLLATE DATABASE_DEFAULT NULL, s int NULL, e int NULL, sl int NULL, sc int NULL, el int NULL, cs int NULL,
                  argf nvarchar(100) COLLATE DATABASE_DEFAULT NULL, kwf nvarchar(100) COLLATE DATABASE_DEFAULT NULL,
                  kwn nvarchar(100) COLLATE DATABASE_DEFAULT NULL, kwv nvarchar(100) COLLATE DATABASE_DEFAULT NULL);
INSERT #ca (i, callee, isNew, args, arg0, s, e, sl, sc, el, cs, argf, kwf, kwn, kwv)
SELECT n.i, LEFT(REPLACE(REPLACE(REPLACE(REPLACE(SUBSTRING(@text, ce.s + 1, ce.e - ce.s), NCHAR(13), N''), NCHAR(10), N''), NCHAR(9), N''), N' ', N''), 800),
       ISNULL(r.isNew, 0), (SELECT COUNT(*) FROM #n a WHERE a.p = n.i AND a.f = r.arguments),
       (SELECT TOP (1) a.x FROM #n a WHERE a.p = n.i AND a.f = r.arguments AND a.o <= 1
          AND a.t IN (SELECT t FROM @lt) ORDER BY a.o),
       n.s, n.e, n.sl, n.sc, n.el, ce.s, r.arguments, r.keywords, NULL, r.keywordValue
FROM @rc r
JOIN #n n ON n.t = r.type
CROSS APPLY (SELECT TOP (1) c.s, c.e FROM #n c WHERE c.p = n.i AND c.f = r.callee AND c.s IS NOT NULL ORDER BY c.o) ce;
-- A call's root: its callee's leading name, of the characters the authority says a name is made of.
DECLARE @nameChars nvarchar(40) = JSON_VALUE(@auth, N'$.form.identifierCharacters');
UPDATE #ca SET root = CASE WHEN LEN(@nameChars) > 0
    THEN LEFT(callee, ISNULL(NULLIF(PATINDEX(N'%[^' + @nameChars + N']%' COLLATE Latin1_General_100_BIN2, callee), 0) - 1, LEN(callee)))
    ELSE callee END;
UPDATE c SET fn = (SELECT TOP (1) f.i FROM #fn f WHERE f.s <= c.s AND f.e >= c.e ORDER BY f.s DESC, f.e ASC) FROM #ca c;
-- require('m'): an import made by a call.
DECLARE @require nvarchar(100) = JSON_VALUE(@auth, N'$.observe.require');
INSERT #im (i, local, module, imported, s, e, sl, el)
SELECT c.i, nm.x, c.arg0, N'default', c.s, c.e, c.sl, c.el
FROM #ca c JOIN #n n ON n.i = c.i JOIN #n vd ON vd.i = n.p
CROSS APPLY (SELECT TOP (1) x FROM #n k WHERE k.p = vd.i AND k.x IS NOT NULL ORDER BY k.s) nm
WHERE @require IS NOT NULL AND c.callee = @require AND c.arg0 IS NOT NULL;
-- What each call's root is bound to: a parameter of a function it is made in, an import, a declaration of the file,
-- the runtime's name, the receiver itself (by the names the authority gives it), or nothing the file says.
DECLARE @receivers TABLE (r nvarchar(100) COLLATE Latin1_General_100_BIN2 PRIMARY KEY);
INSERT @receivers SELECT DISTINCT [value] FROM OPENJSON(@auth, N'$.observe.receivers') WHERE LEN([value]) > 0;
UPDATE c SET binding = CASE
        WHEN c.root = N'' THEN 'expression'
        WHEN EXISTS (SELECT 1 FROM #pa p JOIN #fn f ON f.i = p.fn WHERE p.name = c.root AND f.s <= c.s AND f.e >= c.e) THEN 'parameter'
        WHEN im.local IS NOT NULL THEN 'import'
        WHEN c.root IN (SELECT r FROM @receivers) THEN 'receiver'
        WHEN EXISTS (SELECT 1 FROM #dl d WHERE d.name = c.root) THEN 'local'
        WHEN g.name IS NOT NULL THEN 'global'
        ELSE 'unresolved' END,
    module = im.module, imported = im.imported, kind = g.kind
FROM #ca c
OUTER APPLY (SELECT TOP (1) m.local, m.module, m.imported FROM #im m WHERE m.local = c.root ORDER BY m.s) im
LEFT JOIN #gl g ON g.name = c.root;

-- 9. The entry and its reach, by the file's references. A top-level function uses another when an identifier in it
--    names that function as a reference (not as a member, a declared name or a label the authority excludes): a call,
--    a default, a value passed on. The entry is the exported function no other function uses: the only one, or of
--    several the one whose reach makes the most calls outside the file, the first by position on a tie; where every
--    exported function is used, the one whose reach calls furthest outside; with none exported, the file itself.
--    A reach is the functions a function uses, transitively, and every function they hold.
DECLARE @entry int, @entryName nvarchar(400), @entryHow nvarchar(200), @exports int = (SELECT COUNT(*) FROM #fn WHERE exported = 1);
CREATE TABLE #reach (fn int NOT NULL PRIMARY KEY);
CREATE TABLE #uses (fn int NOT NULL, used int NOT NULL, PRIMARY KEY (fn, used));
INSERT #uses
SELECT DISTINCT src.i, t.i
FROM #n n
JOIN #n pn ON pn.i = n.p
JOIN #fn t ON t.name = n.x AND t.depth = 0
CROSS APPLY (SELECT TOP (1) f.i FROM #fn f WHERE f.depth = 0 AND f.s <= n.s AND f.e >= n.e ORDER BY f.s, f.i) src
WHERE n.t IN (SELECT t FROM @it) AND n.x IS NOT NULL AND src.i <> t.i
  AND NOT EXISTS (SELECT 1 FROM @ex x WHERE x.t = pn.t AND x.f = n.f);
CREATE TABLE #cr (c int NOT NULL, fn int NOT NULL, PRIMARY KEY (c, fn));
INSERT #cr SELECT f.i, f.tf FROM #fn f WHERE f.exported = 1 AND f.tf IS NOT NULL;
DECLARE @grew int = 1, @rounds int = 0;
WHILE @grew > 0 AND @rounds < 200
BEGIN
    INSERT #cr SELECT DISTINCT r.c, u.used FROM #cr r JOIN #uses u ON u.fn = r.fn
    WHERE NOT EXISTS (SELECT 1 FROM #cr x WHERE x.c = r.c AND x.fn = u.used);
    SET @grew = @@ROWCOUNT; SET @rounds += 1;
END;
DECLARE @candidates TABLE (fn int PRIMARY KEY, outside int, used bit);
INSERT @candidates
SELECT e.i, (SELECT COUNT(*) FROM #cr r JOIN #fn g ON g.tf = r.fn JOIN #ca c ON c.fn = g.i
             WHERE r.c = e.i AND (c.binding = 'import' OR (c.binding = 'global' AND c.kind <> N'value'))),
       CASE WHEN EXISTS (SELECT 1 FROM #uses u WHERE u.used = e.tf) THEN 1 ELSE 0 END
FROM #fn e WHERE e.exported = 1;
DECLARE @roots int = (SELECT COUNT(*) FROM @candidates WHERE used = 0);
SELECT TOP (1) @entry = c.fn FROM @candidates c JOIN #fn f ON f.i = c.fn ORDER BY c.used, c.outside DESC, f.s;
SET @entryHow = CASE WHEN @exports = 1 THEN N'the only exported function'
                     WHEN @roots = 1 THEN N'the only exported function no other function uses'
                     WHEN @roots > 1 THEN N'of the exported functions no other function uses, the one whose reach calls furthest outside'
                     WHEN @exports > 1 THEN N'the exported function whose reach calls furthest outside'
                     ELSE N'the file itself: it exports no function' END;
IF @entry IS NOT NULL
BEGIN
    SET @entryName = (SELECT name FROM #fn WHERE i = @entry);
    INSERT #reach SELECT DISTINCT g.i FROM #cr r JOIN #fn g ON g.tf = r.fn WHERE r.c = @entry;
END
ELSE
BEGIN
    SET @entryName = LEFT(@name, CHARINDEX(N'.', @name + N'.') - 1);
    INSERT #reach SELECT i FROM #fn;
END;

-- 10. The steps: each distinct call outside the file that the entry reaches (an import, or a runtime name that is not
--     a value mechanic), in the order it is first made, with the DEPENDENCY it binds by the authority's naming.
CREATE TABLE #st (ord int NOT NULL PRIMARY KEY, id varchar(80) COLLATE Latin1_General_100_BIN2 NULL, callee nvarchar(800) COLLATE Latin1_General_100_BIN2 NOT NULL,
                  i int NOT NULL, calls int NOT NULL, dependency varchar(120) COLLATE Latin1_General_100_BIN2 NULL, status varchar(20) NULL, dkind varchar(20) NULL);
INSERT #st (ord, callee, i, calls)
SELECT ROW_NUMBER() OVER (ORDER BY MIN(c.s)), c.callee, MIN(CASE WHEN c.rk = 1 THEN c.i END), COUNT(*)
FROM (SELECT c0.*, ROW_NUMBER() OVER (PARTITION BY c0.callee ORDER BY c0.s, c0.i) AS rk FROM #ca c0) c
WHERE (c.fn IN (SELECT fn FROM #reach) OR (@entry IS NULL AND c.fn IS NULL))
  AND (c.binding = 'import' OR (c.binding = 'global' AND c.kind <> N'value')) AND c.callee <> ISNULL(@require, N'')
GROUP BY c.callee;
-- An id from the callee's words: camelCase and dots split, lower case, joined by '-'.
DECLARE @o int = 1, @max int = (SELECT COUNT(*) FROM #st), @w nvarchar(800), @id varchar(200), @ch nchar(1), @k int, @prev nchar(1);
WHILE @o <= @max
BEGIN
    SELECT @w = callee FROM #st WHERE ord = @o;
    SET @id = ''; SET @k = 1; SET @prev = N' ';
    WHILE @k <= LEN(@w) AND LEN(@id) < 60
    BEGIN
        SET @ch = SUBSTRING(@w, @k, 1);
        IF @ch LIKE N'[A-Z]' COLLATE Latin1_General_100_BIN2
            SET @id += CASE WHEN @prev LIKE N'[a-z0-9]' COLLATE Latin1_General_100_BIN2 THEN '-' ELSE '' END + LOWER(@ch)
        ELSE IF @ch LIKE N'[a-z0-9]' COLLATE Latin1_General_100_BIN2
            SET @id += @ch
        ELSE IF RIGHT(@id, 1) <> '-' AND LEN(@id) > 0
            SET @id += '-';
        SET @prev = @ch; SET @k += 1;
    END;
    SET @id = TRIM('-' FROM @id);
    IF @id = '' OR @id LIKE '[0-9]%' SET @id = CONCAT('call-', @o);
    IF EXISTS (SELECT 1 FROM #st WHERE id = @id) SET @id = CONCAT(@id, '-', @o);
    UPDATE #st SET id = @id WHERE ord = @o;
    SET @o += 1;
END;
-- The DEPENDENCY each step binds: a local module is the file beside this one, read into its own circuit; a package
-- or the runtime's name is named by the authority. It is reused when the estate declares it, else declared.
-- A module is local, or the runtime's own, by the prefixes the authority names for each.
DECLARE @localPrefix TABLE (p nvarchar(40) COLLATE DATABASE_DEFAULT PRIMARY KEY);
INSERT @localPrefix SELECT DISTINCT [value] FROM OPENJSON(@auth, N'$.dependencies.local.prefixes') WHERE LEN([value]) > 0;
DECLARE @builtinPrefix nvarchar(40) = JSON_VALUE(@auth, N'$.dependencies.builtin.prefix'),
        @builtinId nvarchar(200) = JSON_VALUE(@auth, N'$.dependencies.builtin.id'),
        @packageId nvarchar(200) = JSON_VALUE(@auth, N'$.dependencies.package.id'),
        @globalId nvarchar(200) = JSON_VALUE(@auth, N'$.dependencies.global.id'),
        @localId nvarchar(200) = ISNULL(JSON_VALUE(@auth, N'$.dependencies.local.id'), N'{stem}'),
        @localSep nvarchar(8) = JSON_VALUE(@auth, N'$.dependencies.local.separator');
UPDATE s SET dkind = CASE WHEN c.binding = 'global' THEN 'global'
                          WHEN EXISTS (SELECT 1 FROM @localPrefix l WHERE LEFT(c.module COLLATE DATABASE_DEFAULT, LEN(l.p)) = l.p) THEN 'local'
                          WHEN LEN(@builtinPrefix) > 0 AND LEFT(c.module COLLATE DATABASE_DEFAULT, LEN(@builtinPrefix)) = @builtinPrefix THEN 'builtin'
                          ELSE 'package' END
FROM #st s JOIN #ca c ON c.i = s.i;
-- A name as an id part: lower case, each run of other characters one '-'.
UPDATE s SET dependency = LEFT(CASE s.dkind
        WHEN 'global' THEN REPLACE(@globalId, N'{kind}', c.kind)
        WHEN 'builtin' THEN REPLACE(@builtinId, N'{name}', SUBSTRING((c.module COLLATE DATABASE_DEFAULT), LEN(@builtinPrefix) + 1, 200))
        WHEN 'package' THEN REPLACE(@packageId, N'{name}', (c.module COLLATE DATABASE_DEFAULT))
        ELSE ls.stem END, 120)
FROM #st s JOIN #ca c ON c.i = s.i
-- A local module's stem: its last part after the separator the authority names, without a file extension; a module
-- that is only marks (from . import a) is named by what it imports.
CROSS APPLY (SELECT CASE WHEN LEN(@localSep) > 0
        THEN REVERSE(LEFT(REVERSE(c.module COLLATE DATABASE_DEFAULT), CHARINDEX(REVERSE(@localSep), REVERSE(@localSep + (c.module COLLATE DATABASE_DEFAULT))) - 1))
        ELSE c.module COLLATE DATABASE_DEFAULT END AS seg) lp
CROSS APPLY (SELECT REPLACE(@localId, N'{stem}', ISNULL(NULLIF(CASE WHEN CHARINDEX(N'.', lp.seg) > 1 THEN LEFT(lp.seg, CHARINDEX(N'.', lp.seg) - 1)
        ELSE lp.seg END, N''), NULLIF(c.imported COLLATE DATABASE_DEFAULT, N'*'))) AS stem) ls;
-- normalize: lower case, letters and digits, runs of anything else as one '-'
SET @o = 1;
WHILE @o <= @max
BEGIN
    SELECT @w = dependency FROM #st WHERE ord = @o;
    SET @id = ''; SET @k = 1; SET @prev = N' ';
    WHILE @k <= LEN(@w)
    BEGIN
        SET @ch = SUBSTRING(@w, @k, 1);
        IF @ch LIKE N'[A-Z]' COLLATE Latin1_General_100_BIN2 AND @prev LIKE N'[a-z0-9]' COLLATE Latin1_General_100_BIN2 SET @id += '-';
        IF @ch LIKE N'[A-Za-z0-9]' COLLATE Latin1_General_100_BIN2 SET @id += LOWER(@ch)
        ELSE IF RIGHT(@id, 1) <> '-' AND LEN(@id) > 0 SET @id += '-';
        SET @prev = @ch; SET @k += 1;
    END;
    UPDATE #st SET dependency = LEFT(TRIM('-' FROM @id), 80) WHERE ord = @o;
    SET @o += 1;
END;
UPDATE s SET status = CASE WHEN EXISTS (
        SELECT 1 FROM model.semantic_object o JOIN model.identity_namespace ns ON ns.namespace_pk = o.namespace_pk
        WHERE o.object_kind = 'DEPENDENCY' AND ns.namespace_id = N'sidefx:dependencies' AND o.declared_id = s.dependency) THEN 'REUSE' ELSE 'DECLARE' END
FROM #st s;

-- 11. The reading, in the shape the program is arranged from, each element with how it was made; and the file's text
--     with its lines numbered from 1, as a model reads it (a last newline opens no line of its own).
DECLARE @lineCount int = (SELECT COUNT(*) FROM #l) - CASE WHEN (SELECT line FROM #l WHERE n = (SELECT MAX(n) FROM #l)) = N'' AND (SELECT COUNT(*) FROM #l) > 1 THEN 1 ELSE 0 END;
DECLARE @width int = LEN(CONVERT(nvarchar(12), @lineCount));
DECLARE @numbered nvarchar(max) = (SELECT STRING_AGG(CONVERT(nvarchar(max), RIGHT(REPLICATE(N' ', @width) + CONVERT(nvarchar(12), n), @width) + N'| ' + line), NCHAR(10)) WITHIN GROUP (ORDER BY n) FROM #l WHERE n <= @lineCount);
DECLARE @parser nvarchar(max) = JSON_QUERY(@auth, N'$.parser');
DECLARE @capId varchar(80);
SET @w = ISNULL(@entryName, N'source'); SET @id = ''; SET @k = 1; SET @prev = N' ';
WHILE @k <= LEN(@w) AND LEN(@id) < 70
BEGIN
    SET @ch = SUBSTRING(@w, @k, 1);
    IF @ch LIKE N'[A-Z]' COLLATE Latin1_General_100_BIN2 AND @prev LIKE N'[a-z0-9]' COLLATE Latin1_General_100_BIN2 SET @id += '-';
    IF @ch LIKE N'[A-Za-z0-9]' COLLATE Latin1_General_100_BIN2 SET @id += LOWER(@ch)
    ELSE IF RIGHT(@id, 1) <> '-' AND LEN(@id) > 0 SET @id += '-';
    SET @prev = @ch; SET @k += 1;
END;
SET @capId = TRIM('-' FROM @id);
IF @capId = '' OR @capId LIKE '[0-9]%' SET @capId = 'read-source';
-- The construct each derived element is, by line: the entry's signature, each parameter and default, each step's
-- first call, each guard, return, raise and catch the entry reaches.
CREATE TABLE #k (ord int IDENTITY(1, 1) PRIMARY KEY, kind varchar(20), node int, sl int, el int, s int, e int,
                 part nvarchar(200), step varchar(80) NULL, says nvarchar(400), what nvarchar(100), ts int NULL, te int NULL,
                 cid varchar(40) NULL);
INSERT #k (kind, node, sl, el, s, e, part, says, what)
SELECT 'signature', f.i, f.sl, f.sl, f.s, f.e, N'capability', CONCAT(N'The function ', f.name, N', the entry: ', @entryHow, N'.'), N'function'
FROM #fn f WHERE f.i = @entry;
INSERT #k (kind, node, sl, el, s, e, part, says, what)
SELECT CASE WHEN p.dflt IS NULL THEN 'parameter' ELSE 'default' END, p.i, p.sl, p.el, p.s, p.e,
       CASE WHEN p.given = 1 THEN CONCAT(N'field:', p.name) ELSE N'given' END,
       CONCAT(N'The parameter ', p.name, CASE WHEN p.seam = 1 THEN CONCAT(N', by default the function ', p.dflt, N': its calls are steps')
                                              WHEN p.rest = 1 THEN N', the rest of what it is given'
                                              WHEN p.dflt IS NULL THEN N'' ELSE CONCAT(N', by default ', LEFT(p.dflt, 80)) END, N'.'), N'parameter'
FROM #pa p WHERE p.fn = @entry AND p.name NOT LIKE N'%[^A-Za-z0-9_$]%' ORDER BY p.ord;
INSERT #k (kind, node, sl, el, s, e, part, step, says, what)
SELECT 'call', c.i, c.sl, c.el, c.s, c.e, CONCAT(N'operation:', st.id), st.id,
       CONCAT(N'Calls ', st.callee, CASE st.dkind WHEN 'global' THEN CONCAT(N', the runtime''s ', c.kind, N' name')
                                               ELSE CONCAT(N' from ', c.module) END, N'.'), N'call'
FROM #st st JOIN #ca c ON c.i = st.i ORDER BY st.ord;
-- The ways a function leaves (a return or a raise) and its catches, each with the function it is made in; and the
-- words its literals and names hold in UPPER_SNAKE_CASE, the codes a raise or a return can be named by.
DECLARE @exit TABLE (t nvarchar(100) COLLATE DATABASE_DEFAULT PRIMARY KEY, kind varchar(10) NOT NULL);
INSERT @exit SELECT DISTINCT type, 'raise' FROM OPENJSON(@auth, N'$.observe.raise') WITH (type nvarchar(100) '$.type');
INSERT @exit SELECT DISTINCT type, 'return' FROM OPENJSON(@auth, N'$.observe.return') WITH (type nvarchar(100) '$.type')
WHERE type NOT IN (SELECT t FROM @exit);
INSERT @exit SELECT DISTINCT type, 'catch' FROM OPENJSON(@auth, N'$.observe.catch') WITH (type nvarchar(100) '$.type')
WHERE type NOT IN (SELECT t FROM @exit);
CREATE TABLE #x (i int NOT NULL PRIMARY KEY, kind varchar(10) NOT NULL, fn int NULL, s int NULL, e int NULL);
INSERT #x (i, kind, fn, s, e)
SELECT n.i, x.kind, (SELECT TOP (1) f.i FROM #fn f WHERE f.s <= n.s AND f.e >= n.e ORDER BY f.s DESC, f.i), n.s, n.e
FROM #n n JOIN @exit x ON x.t = n.t;
CREATE TABLE #up (i int NOT NULL PRIMARY KEY, s int NOT NULL, x nvarchar(80) COLLATE Latin1_General_100_BIN2 NOT NULL, lit bit NOT NULL);
INSERT #up (i, s, x, lit)
SELECT n.i, n.s, LEFT(n.x, 80), CASE WHEN l.t IS NULL THEN 0 ELSE 1 END
FROM #n n LEFT JOIN @lt l ON l.t = n.t
WHERE n.s IS NOT NULL AND LEN(n.x) BETWEEN 2 AND 80 AND n.x LIKE N'[A-Z][A-Z0-9_]%' COLLATE Latin1_General_100_BIN2
  AND n.x NOT LIKE N'%[^A-Z0-9_]%' COLLATE Latin1_General_100_BIN2 AND n.x LIKE N'%[A-Z]%[A-Z]%' COLLATE Latin1_General_100_BIN2;
-- A guard the entry reaches whose branch leaves the function it is in.
INSERT #k (kind, node, sl, el, s, e, part, says, what, ts, te)
SELECT 'guard', n.i, n.sl, ISNULL(cnd.el, n.sl), n.s, n.e, N'given', CONCAT(N'When ', LEFT(SUBSTRING(@text, cnd.s + 1, cnd.e - cnd.s), 120), N'.'),
       n.t, thn.s, thn.e
FROM @rg r
JOIN #n n ON n.t = r.type
CROSS APPLY (SELECT TOP (1) f.i AS fn FROM #fn f WHERE f.s <= n.s AND f.e >= n.e ORDER BY f.s DESC, f.i) inside
CROSS APPLY (SELECT TOP (1) c.s, c.e, c.el FROM #n c WHERE c.p = n.i AND c.f = r.condition ORDER BY c.o) cnd
CROSS APPLY (SELECT TOP (1) c.s, c.e FROM #n c WHERE c.p = n.i AND c.f = r.[then] ORDER BY c.o) thn
WHERE inside.fn IN (SELECT fn FROM #reach)
  AND EXISTS (SELECT 1 FROM #x q WHERE q.kind IN ('raise', 'return') AND q.fn = inside.fn AND q.s >= thn.s AND q.e <= thn.e);
-- Each return of the entry, named by the first UPPER_SNAKE word its value holds, else ANSWERED.
INSERT #k (kind, node, sl, el, s, e, part, says, what)
SELECT 'return', n.i, n.sl, n.el, n.s, n.e, CONCAT(N'variant:', ISNULL(cd.x, N'ANSWERED')), CONCAT(N'Answers', ISNULL(N' ' + cd.x, N''), N'.'), n.t
FROM #x q JOIN #n n ON n.i = q.i
OUTER APPLY (SELECT TOP (1) u.x FROM #up u WHERE u.s >= q.s AND u.s < q.e AND u.i <> q.i ORDER BY u.s, u.i) cd
WHERE q.kind = 'return' AND q.fn = @entry;
-- Each raise the entry reaches, named by the first UPPER_SNAKE literal it holds.
INSERT #k (kind, node, sl, el, s, e, part, says, what)
SELECT 'raise', n.i, n.sl, n.el, n.s, n.e, CONCAT(N'variant:', ISNULL(cd.x, N'FAILED')), CONCAT(N'Fails', ISNULL(N' with ' + cd.x, N''), N'.'), n.t
FROM #x q JOIN #n n ON n.i = q.i
OUTER APPLY (SELECT TOP (1) u.x FROM #up u WHERE u.lit = 1 AND u.s >= q.s AND u.s < q.e ORDER BY u.s, u.i) cd
WHERE q.kind = 'raise' AND q.fn IN (SELECT fn FROM #reach);
-- Each catch the entry reaches.
INSERT #k (kind, node, sl, el, s, e, part, says, what)
SELECT 'catch', n.i, n.sl, n.sl, n.s, n.e, N'then', N'Catches a failure.', n.t
FROM #x q JOIN #n n ON n.i = q.i
WHERE q.kind = 'catch' AND q.fn IN (SELECT fn FROM #reach);
-- A raise its code does not name fails with its error's own name, in UPPER_SNAKE_CASE (ValueError: VALUE_ERROR).
DECLARE @rk TABLE (ord int PRIMARY KEY, x nvarchar(400));
INSERT @rk SELECT k.ord, (SELECT TOP (1) q.x FROM #n q WHERE q.s >= k.s AND q.e <= k.e AND q.i <> k.node AND q.x IS NOT NULL
                           AND q.t IN (SELECT t FROM @it) ORDER BY q.s, q.i)
FROM #k k WHERE k.kind = 'raise' AND k.part = N'variant:FAILED';
DECLARE @ro int = (SELECT MIN(ord) FROM @rk), @rname varchar(80);
WHILE @ro IS NOT NULL
BEGIN
    SELECT @w = x FROM @rk WHERE ord = @ro;
    SET @rname = ''; SET @k = 1; SET @prev = N' ';
    WHILE @k <= LEN(ISNULL(@w, N'')) AND LEN(@rname) < 70
    BEGIN
        SET @ch = SUBSTRING(@w, @k, 1);
        IF @ch LIKE N'[A-Z]' COLLATE Latin1_General_100_BIN2 AND @prev LIKE N'[a-z0-9]' COLLATE Latin1_General_100_BIN2 SET @rname += '_';
        IF @ch LIKE N'[A-Za-z0-9]' COLLATE Latin1_General_100_BIN2 SET @rname += UPPER(@ch)
        ELSE IF RIGHT(@rname, 1) <> '_' AND LEN(@rname) > 0 SET @rname += '_';
        SET @prev = @ch; SET @k += 1;
    END;
    SET @rname = TRIM('_' FROM @rname);
    IF @rname LIKE '[A-Z]%' UPDATE #k SET part = CONCAT(N'variant:', @rname), says = CONCAT(N'Fails with ', @rname, N'.') WHERE ord = @ro;
    SET @ro = (SELECT MIN(ord) FROM @rk WHERE ord > @ro);
END;
-- A guard is a rule: it ends in the outcome of the first raise or return its branch holds.
UPDATE g SET part = x.part FROM #k g
CROSS APPLY (SELECT TOP (1) r.part FROM #k r WHERE r.kind IN ('raise', 'return') AND r.s >= g.ts AND r.e <= g.te ORDER BY r.s, r.ord) x
WHERE g.kind = 'guard';
-- Each construct's id: its kind and its place among its kind.
WITH c AS (SELECT cid, CONCAT(kind, '-', ROW_NUMBER() OVER (PARTITION BY kind ORDER BY s, ord)) AS id FROM #k) UPDATE c SET cid = id;
-- The outcomes: each way the entry ends, by the outcome its returns and raises name; one that returns nothing answers.
DECLARE @silent bit = CASE WHEN EXISTS (SELECT 1 FROM #k WHERE kind = 'return') THEN 0 ELSE 1 END;
DECLARE @outcomes nvarchar(max) = (
    SELECT o.id, o.classification, CONCAT(CASE o.classification WHEN 'failure' THEN N'Fails with ' ELSE N'Answers ' END, o.id, N'.') AS say,
           JSON_QUERY((SELECT JSON_QUERY(N'[' + STRING_AGG(N'"' + k2.cid + N'"', N',') WITHIN GROUP (ORDER BY k2.s) + N']') AS constructs,
                              JSON_QUERY(CONCAT(N'[', MIN(k2.sl), N',', MAX(k2.el), N']')) AS lines
                       FROM #k k2 WHERE (k2.part = N'variant:' + o.id AND k2.kind IN ('return', 'raise'))
                                     OR (@silent = 1 AND o.id = N'ANSWERED' AND k2.kind = 'signature') FOR JSON PATH, WITHOUT_ARRAY_WRAPPER)) AS [when]
    FROM (SELECT SUBSTRING(k.part, 9, 80) AS id, MIN(CASE WHEN k.kind = 'raise' THEN 'failure' ELSE 'success' END) AS classification, MIN(k.s) AS s
          FROM #k k WHERE k.part LIKE N'variant:%' AND k.kind IN ('return', 'raise') GROUP BY SUBSTRING(k.part, 9, 80)
          UNION ALL SELECT N'ANSWERED', 'success', k.s FROM #k k WHERE k.kind = 'signature' AND @silent = 1) o
    ORDER BY CASE o.classification WHEN 'success' THEN 0 ELSE 1 END, o.s FOR JSON PATH);
-- Each step's request, from its call's arguments in order and its keyword arguments by name: a literal is its value; a
-- name is a path into what the entry is given, or into the scope it is bound in; any other expression is carried as
-- its source, a value the reading does not resolve.
CREATE TABLE #ar (ci int NOT NULL, o int NOT NULL, i int NOT NULL, kw nvarchar(200) NULL, op varchar(10) NULL, value nvarchar(max) NULL,
                  [from] varchar(10) NULL, path nvarchar(400) NULL, [source] nvarchar(400) NULL, j nvarchar(max) NULL);
INSERT #ar (ci, o, i, kw) SELECT c.i, a.o, a.i, NULL FROM #st st JOIN #ca c ON c.i = st.i JOIN #n a ON a.p = c.i AND a.f = c.argf;
INSERT #ar (ci, o, i, kw)
SELECT c.i, kn.o, v.i, kn.x FROM #st st JOIN #ca c ON c.i = st.i JOIN #n kn ON kn.p = c.i AND kn.f = c.kwf
CROSS APPLY (SELECT TOP (1) n.i FROM #n n WHERE n.p = kn.i AND n.f = c.kwv ORDER BY n.o) v WHERE kn.x IS NOT NULL;
UPDATE r SET op = CASE WHEN l.t IS NOT NULL OR d.t IS NULL OR a.x IS NULL THEN 'literal' ELSE 'path' END,
             value = CASE WHEN l.t IS NOT NULL THEN a.x END,
             path = CASE WHEN l.t IS NULL AND d.t IS NOT NULL THEN a.x END,
             [from] = CASE WHEN l.t IS NULL AND d.t IS NOT NULL AND a.x IS NOT NULL
                            AND NOT EXISTS (SELECT 1 FROM #pa p WHERE p.fn = @entry AND p.given = 1 AND p.name = a.x) THEN 'scope' END,
             [source] = CASE WHEN l.t IS NULL AND (d.t IS NULL OR a.x IS NULL) THEN LEFT(SUBSTRING(@text, a.s + 1, a.e - a.s), 400) END
FROM #ar r JOIN #n a ON a.i = r.i LEFT JOIN @lt l ON l.t = a.t LEFT JOIN @it d ON d.t = a.t;
UPDATE r SET j = (SELECT r.op AS op, r.value AS value, r.[from] AS [from], r.path AS path, r.[source] AS [source] FOR JSON PATH, WITHOUT_ARRAY_WRAPPER) FROM #ar r;
DECLARE @mappings nvarchar(max) = (SELECT @authorityId AS id, JSON_VALUE(@auth, N'$.authorityVersion') AS version, @authDigest AS digest FOR JSON PATH, WITHOUT_ARRAY_WRAPPER);
DECLARE @derivedBy nvarchar(max) = (SELECT JSON_VALUE(@auth, N'$.parser.revision') AS parser, @authorityId AS mappings,
                                           JSON_VALUE(@auth, N'$.authorityVersion') AS version FOR JSON PATH, WITHOUT_ARRAY_WRAPPER);
-- The entry's returned object, member by member (the code's answer and the circuit's).
DECLARE @objType nvarchar(100) = JSON_VALUE(@auth, N'$.observe.object.type'), @objMember nvarchar(100) = JSON_VALUE(@auth, N'$.observe.object.member'),
        @objKey nvarchar(100) = JSON_VALUE(@auth, N'$.observe.object.key');
DECLARE @returns nvarchar(max) = (
    SELECT DISTINCT TOP (40) kx.x AS code, kx.x AS circuit
    FROM #n rt JOIN #n ob ON ob.p = rt.i AND ob.t = @objType JOIN #n mb ON mb.p = ob.i AND mb.f = @objMember
    CROSS APPLY (SELECT CASE WHEN @objKey IS NULL THEN mb.x ELSE (SELECT TOP (1) c.x FROM #n c WHERE c.p = mb.i AND c.f = @objKey ORDER BY c.o) END AS x) kx
    WHERE rt.i IN (SELECT node FROM #k WHERE kind = 'return') AND kx.x LIKE N'[A-Za-z]%' AND kx.x NOT LIKE N'%[^A-Za-z0-9_]%'
    FOR JSON PATH);
SELECT (
    SELECT N'OBSERVED' AS status, @language AS language, @name AS [file.name], @digest AS [file.digest], @text AS [text],
           @lineCount AS lineCount, @numbered AS numbered, JSON_QUERY(@questions) AS questions,
           JSON_QUERY(@parser) AS parser, JSON_QUERY(@mappings) AS mappings,
           (SELECT COUNT(*) FROM #n) AS [nodes], TRY_CONVERT(int, JSON_VALUE(@syntax, N'$.' + ISNULL(JSON_VALUE(@auth, N'$.form.errorCount'), N'_'))) AS errors,
           @entryName AS [entry.name], @entryHow AS [entry.how],
           JSON_QUERY(ISNULL((SELECT f.name AS name, f.sl AS line FROM #fn f WHERE f.exported = 1 ORDER BY f.s FOR JSON PATH), N'[]')) AS [entry.candidates],
           JSON_QUERY(ISNULL((SELECT m.local, m.module, m.imported, m.sl AS line FROM #im m ORDER BY m.s, m.local FOR JSON PATH), N'[]')) AS imports,
           JSON_QUERY(ISNULL((SELECT f.name, f.exported, f.async, f.sl AS line, f.el AS [end],
                                     JSON_QUERY(ISNULL((SELECT p.name, p.dflt AS [default] FROM #pa p WHERE p.fn = f.i ORDER BY p.ord FOR JSON PATH), N'[]')) AS parameters
                              FROM #fn f WHERE f.name IS NOT NULL ORDER BY f.s FOR JSON PATH), N'[]')) AS functions,
           JSON_QUERY(ISNULL((SELECT c.binding, COUNT(*) AS calls FROM #ca c GROUP BY c.binding FOR JSON PATH), N'[]')) AS bindings,
           JSON_QUERY(ISNULL((SELECT DISTINCT TOP (60) c.root AS name FROM #ca c WHERE c.binding = 'unresolved' FOR JSON PATH), N'[]')) AS unresolved,
           -- the reading
           @capId AS [reading.capability.id],
           JSON_QUERY((SELECT @entryName AS name,
                              JSON_QUERY(ISNULL((SELECT N'{' + STRING_AGG(N'"' + STRING_ESCAPE(r.root, 'json') + N'":"' + r.id + N'"', N',') + N'}'
                                                  FROM (SELECT DISTINCT c.root, MIN(st.id) AS id FROM #st st JOIN #ca c ON c.i = st.i
                                                        WHERE c.binding = 'import' GROUP BY c.root) r), N'{}')) AS deps
                       FOR JSON PATH, WITHOUT_ARRAY_WRAPPER)) AS [reading.entry],
           -- A given value's type: its annotation's, else its default's by the default's node type, its constant word or
           -- its quote as the authority names them, else a numeral's; else an object.
           JSON_QUERY(ISNULL((SELECT p.name, COALESCE(p.type, CASE WHEN p.dflt IS NULL THEN 'object' END,
                                                  CASE WHEN p.dt NOT LIKE N'%[^A-Za-z0-9_]%' THEN JSON_VALUE(@auth, N'$.observe.parameter.defaults.types."' + p.dt + N'"') END,
                                                  CASE WHEN TRIM(p.dflt) NOT LIKE N'%[^A-Za-z0-9_]%' THEN JSON_VALUE(@auth, N'$.observe.parameter.defaults.constants."' + TRIM(p.dflt) + N'"') END,
                                                  CASE WHEN p.dflt LIKE N'[0-9]%' AND p.dflt NOT LIKE N'%[^0-9]%' THEN 'integer'
                                                       WHEN TRY_CONVERT(float, p.dflt) IS NOT NULL THEN 'number' END,
                                                  CASE WHEN EXISTS (SELECT 1 FROM OPENJSON(@auth, N'$.observe.parameter.defaults.quotes') q
                                                                    WHERE LEN(q.[value]) > 0 AND LEFT(p.dflt, LEN(q.[value])) = q.[value] COLLATE DATABASE_DEFAULT) THEN 'string' END,
                                                  'object') AS type,
                                     CASE WHEN p.dflt IS NULL THEN CONVERT(bit, 1) ELSE CONVERT(bit, 0) END AS required,
                                     CONCAT(N'The parameter ', p.name, N' of ', @entryName, N'.') AS [schema.description],
                                     JSON_QUERY((SELECT N'derived' AS how, p.i AS node, p.sl AS line, JSON_QUERY(@derivedBy) AS [by] FOR JSON PATH, WITHOUT_ARRAY_WRAPPER)) AS provenance
                              FROM #pa p WHERE p.fn = @entry AND p.given = 1 ORDER BY p.ord FOR JSON PATH), N'[]')) AS [reading.given],
           JSON_QUERY(ISNULL((SELECT st.id, 'call' AS kind, CONCAT(N'Calls ', st.callee, N'.') AS says,
                                     JSON_QUERY(CONCAT(N'[', c.sl, N',', c.el, N']')) AS lines
                              FROM #st st JOIN #ca c ON c.i = st.i ORDER BY st.ord FOR JSON PATH), N'[]')) AS [reading.steps],
           JSON_QUERY(ISNULL((SELECT st.id AS step, LEFT(LTRIM(SUBSTRING(@text, c.s + 1, CASE WHEN c.e - c.s > 200 THEN 200 ELSE c.e - c.s END)), 200) AS code,
                                     st.dependency AS capability,
                                     JSON_QUERY(N'{"op":"object","fields":{"arguments":{"op":"array","items":['
                                         + ISNULL((SELECT STRING_AGG(a.j, N',') WITHIN GROUP (ORDER BY a.o) FROM #ar a WHERE a.ci = c.i AND a.kw IS NULL), N'') + N']}'
                                         + ISNULL(N',"keywords":{"op":"object","fields":{' + (SELECT STRING_AGG(CONVERT(nvarchar(max), N'"' + STRING_ESCAPE(a.kw, 'json') + N'":') + a.j, N',') WITHIN GROUP (ORDER BY a.o)
                                                  FROM #ar a WHERE a.ci = c.i AND a.kw IS NOT NULL) + N'}}', N'') + N'}}') AS request,
                                     JSON_QUERY((SELECT N'[' + STRING_AGG(N'"' + STRING_ESCAPE(w.value, 'json') + N'"', N',') + N']'
                                                 FROM (SELECT TOP (5) value FROM STRING_SPLIT(st.id, '-') WHERE LEN(value) > 0) w)) AS words,
                                     JSON_QUERY((SELECT st.dependency AS capability, 100 AS match,
                                                        CASE st.dkind WHEN 'global' THEN CONCAT(N'the runtime''s ', c.kind, N' name ', c.root)
                                                             ELSE CONCAT(c.module, N'#', ISNULL(c.imported, c.root)) END AS gives,
                                                        CASE WHEN st.status = 'REUSE' THEN N'' ELSE N'Not declared yet: declared from this reading.' END AS lacks
                                                 FOR JSON PATH)) AS candidates,
                                     N'/' AS gives,
                                     JSON_QUERY((SELECT st.status AS status, st.dependency AS dependency, st.dkind AS kind, c.module, c.imported, c.root,
                                                        st.callee AS callee, st.calls AS sites, c.kind AS runtime FOR JSON PATH, WITHOUT_ARRAY_WRAPPER)) AS binding,
                                     JSON_QUERY((SELECT N'derived' AS how, c.i AS node, n.t AS type, JSON_QUERY(CONCAT(N'[', c.sl, N',', c.sc, N',', c.el, N']')) AS span,
                                                        JSON_QUERY(@derivedBy) AS [by] FOR JSON PATH, WITHOUT_ARRAY_WRAPPER)) AS provenance
                              FROM #st st JOIN #ca c ON c.i = st.i JOIN #n n ON n.i = c.i ORDER BY st.ord FOR JSON PATH), N'[]')) AS [reading.calls],
           JSON_QUERY(ISNULL((SELECT k.cid AS id,
                                     JSON_QUERY(CONCAT(N'[', k.sl, N',', CASE WHEN k.el < k.sl THEN k.sl ELSE k.el END, N']')) AS lines,
                                     LEFT(LTRIM(RTRIM(REPLACE((SELECT line FROM #l WHERE n = k.sl), NCHAR(13), N''))), 200) AS [text],
                                     k.kind, k.says, k.part AS [becomes.part], k.step AS [becomes.step],
                                     JSON_QUERY((SELECT N'derived' AS how, k.node AS node, k.what AS construct, n.t AS type,
                                                        JSON_QUERY(CONCAT(N'[', n.sl, N',', n.sc, N',', n.el, N',', n.ec, N']')) AS span,
                                                        JSON_QUERY(@derivedBy) AS [by] FOR JSON PATH, WITHOUT_ARRAY_WRAPPER)) AS provenance
                              FROM #k k JOIN #n n ON n.i = k.node WHERE k.sl IS NOT NULL ORDER BY k.s, k.ord FOR JSON PATH), N'[]')) AS [reading.constructs],
           JSON_QUERY(ISNULL(@returns, N'[]')) AS [reading.parity.returns],
           JSON_QUERY(ISNULL((SELECT N'{' + STRING_AGG(N'"' + c.code + N'":"' + c.code + N'"', N',') + N'}'
                              FROM (SELECT DISTINCT SUBSTRING(part, 9, 80) AS code FROM #k WHERE kind = 'raise' AND part <> N'variant:FAILED') c), N'{}')) AS [reading.parity.raises],
           JSON_QUERY(ISNULL(@outcomes, N'[]')) AS [reading.outcomes],
           JSON_QUERY(N'[]') AS [reading.examples],
           JSON_QUERY(ISNULL((SELECT N'[' + STRING_AGG(N'"' + dependency + N'"', N',') + N']' FROM (SELECT DISTINCT dependency FROM #st) d), N'[]')) AS [reading.bound]
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER
) AS value;
