-- The coding agent's reads of the estate database for a turn (features/coding-agent-conversations.feature). Reads only:
-- nothing to install. tools/build-agent-catalog.py carries each statement below, from its `-- read:` line to the next, as
-- the statement its capability sends through the declared sql-database-reader (data source sfx-estate-database), which
-- binds the request as @input. Full-line comments are left out of what it carries. Each answers one JSON value.

-- read: pin-turn-objects
-- The capabilities a turn's lines name (@input.ids), each pinned at the generation the estate's current model selects
-- now: its revision, the generation's ordinal among the capability's generations from 1, and that generation's
-- definition digest, so a line still opens onto what it named after later edits (read-declaration reads it by that
-- digest). A capability the estate does not declare has no pin. @input.carry is answered back as it was given, so the
-- step after this one still holds what the turn worked.
SET NOCOUNT ON;
DECLARE @model bigint = (SELECT estate_model_pk FROM source.current_model WHERE singleton_id = 1);
DECLARE @ids TABLE (id nvarchar(400) COLLATE Latin1_General_100_BIN2 NOT NULL PRIMARY KEY);
INSERT INTO @ids (id)
SELECT DISTINCT TOP (200) CONVERT(nvarchar(400), j.value)
FROM OPENJSON(@input, '$.ids') j
WHERE j.type = 1 AND LEN(j.value) BETWEEN 1 AND 400;
DECLARE @pins TABLE (
    id nvarchar(400) COLLATE Latin1_General_100_BIN2 NOT NULL PRIMARY KEY,
    so bigint NOT NULL,
    sod bigint NOT NULL);
INSERT INTO @pins (id, so, sod)
SELECT i.id, so.semantic_object_pk, ec.semantic_object_definition_pk
FROM @ids i
JOIN model.semantic_object so ON so.declared_id = i.id AND so.object_kind = 'CAPABILITY'
JOIN model.identity_namespace n ON n.namespace_pk = so.namespace_pk AND n.namespace_id = N'sidefx:capabilities'
JOIN model.capability c ON c.semantic_object_pk = so.semantic_object_pk
JOIN model.estate_capability ec ON ec.capability_pk = c.capability_pk AND ec.estate_model_pk = @model;
SELECT (
    SELECT JSON_QUERY(ISNULL((
               SELECT p.id,
                      (SELECT COUNT(*) FROM model.semantic_object_definition d
                       WHERE d.semantic_object_pk = p.so AND d.semantic_object_definition_pk <= p.sod) AS revision,
                      'sha256:' + LOWER(CONVERT(varchar(64), sod.definition_digest, 2)) AS digest
               FROM @pins p
               JOIN model.semantic_object_definition sod ON sod.semantic_object_definition_pk = p.sod
               ORDER BY p.id
               FOR JSON PATH), N'[]')) AS pins,
           JSON_QUERY(@input, '$.carry') AS carry
    FOR JSON PATH, WITHOUT_ARRAY_WRAPPER, INCLUDE_NULL_VALUES) AS value;
