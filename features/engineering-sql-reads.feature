# The owner's record, 2026-12-09.
#
# What this file is: the behaviour of the API catalogue's engineering reads of SQL, the backend of sfx-platform's
# `/circuit/api-catalogue` Estate SQL and Identity SQL areas, written as Gherkin. They are host capabilities published to
# the host's catalog store, written in this repo as SEJ graph sources in the bundle's form (sfx-api-host-capability.v1)
# by tools/build-engineering-catalog.py into catalog/engineering, never declared into the estate. The sources are:
# - the sfx-website design api-catalogue-maintenance at ed0ac6b0, README "Engineering, below the catalogue": Estate SQL
#   is the estate database's objects, a dot each, by schema, under the record's changes on a timeline, a red ring an
#   object whose installed digest isn't the one the record last made; an object's lens shows its source, what it uses
#   and is used by, and the capability steps that run it; Identity SQL is the identity database's objects, changed the
#   same way;
# - the owner, 2026-12-09, on the platform's page drawing every area as not available yet: "Do you see the engineering
#   scene where the user clicks on SQL??" (the platform session builds the reads here, as it built the coding agent's
#   commands);
# - sfx-platform docs/request-api-catalogue-engineering-2026-12-08.md and its command table
#   live-circuit/circuit/api-catalogue/data/commands.json, the routes the page calls, and its contracts
#   live-circuit/circuit/api-catalogue/contracts/engineering.schema.json, the documents the reads answer;
# - declarations/32-engineering-sql.reads.sql, the statements the reads send through the declared sql-database-reader.
#
# Status tags:
#   @status:proven         ran on staging through the API, and the run is cited
#   @status:installed      the active catalog holds it (read from its published source, not from a run)
#   @status:unchecked      published to the catalog store, and no run through its route is cited yet
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   digest                 the SHA-256 of a definition's UTF-8 text as lower-case hex: the digest the estate's record
#                          (model.engineering_change before_digest and after_digest) keeps for the same definition
#   the record             the estate's record of engineering changes, model.engineering_change

@project:sfx-api
@approved:2026-12-09
Feature: The estate's and the identity database's SQL objects are read through the API's catalog
  As sfx-platform's API catalogue page, in the browser and the desktop app
  I want the four reads its command table names, each by route
  So that the Estate SQL and Identity SQL areas draw each database as it is installed, and its record, from the API

  Settled from the design and the platform's command table: each read sends one statement of
  declarations/32-engineering-sql.reads.sql through the declared sql-database-reader, on sfx-estate-database or
  sfx-identity-database. Every statement is a SELECT over the database's own catalog views (sys.objects,
  sys.sql_modules, sys.sql_expression_dependencies, sys.columns) or the estate's record and model; nothing is installed
  in either database, and nothing in the image changes. A statement never answers NULL: the reader cannot carry it.

  The statements were read through sql-database-reader on staging on 2026-12-09 before they were built into
  capabilities: the estate (sidefx) held 936 objects in 8 schemas, the identity database (sfx-identity) 139 in 7, and the
  record 905 changes. Every answer, as each capability answers it, held to the platform's contract
  (tools/tests/test_engineering_catalog.py with ENGINEERING_ANSWERS and ENGINEERING_SAMPLES).

  Rule: A database's objects are read as it holds them

    @status:unchecked
    @capability:read-estate-sql-inventory
    Scenario: The inventory lists every object one database holds
      Given a signed-in caller
      When they read GET /sfx/v1/engineering/sql/estate/objects, or /engineering/sql/identity/objects
      Then the answer is estate-sql-inventory.v1 with the database's own name and when it was read
      And each procedure, function, view, trigger and table is listed with its schema, name, type, length, digest,
        when it last changed, how many objects it uses and is used by, and a table's column count
      And a table's length and digest are null

    @status:unchecked
    @capability:read-estate-sql-inventory
    Scenario: Any other database is refused before anything is read
      When a caller reads GET /sfx/v1/engineering/sql/master/objects
      Then the answer is 422 ENGINEERING_SQL_DATABASE_INVALID and no statement reads a database

  Rule: One object is read whole

    @status:unchecked
    @capability:read-estate-sql-object
    Scenario: An estate procedure is read with its source and the steps that run it
      When a caller reads GET /sfx/v1/engineering/sql/estate/objects/analysis.finance_position_analysis_step
      Then the answer is estate-sql-object.v1 with its installed definition and the digest of its UTF-8 text
      And the objects it uses and is used by
      And the capability steps whose port binding names it, of each capability's selected version in the current model:
        analyze-financial-position's prepare and analyze

    @status:unchecked
    @capability:read-estate-sql-object
    Scenario: A table is read with its columns, and an identity object with no steps
      When a caller reads an estate table, or GET /sfx/v1/engineering/sql/identity/objects/evidence.run
      Then the answer names each column in order with its type and whether it takes null, and no source or digest
      And an identity object names no step, because the identity database holds no capability

    @status:unchecked
    @capability:read-estate-sql-object
    Scenario: An object the database does not hold, or a name that is not one, is answered as such
      When a caller reads an object the database does not hold
      Then the answer is 404 ENGINEERING_SQL_OBJECT_NOT_FOUND
      And a name that is not schema.name is refused 422 ENGINEERING_SQL_OBJECT_INVALID before anything is read

  Rule: The estate's record is read oldest first

    @status:unchecked
    @capability:read-engineering-change-record
    Scenario: The record is read a page at a time
      When a caller reads GET /sfx/v1/engineering/sql/estate/changes, then ?after=<next> while next is not null
      Then each page is engineering-change-record.v1 with up to 1,000 changes, oldest first
      And each change names when, its kind, mode, disposition, evidence and note, and every object it changed with the
        digest before and after
      And a cursor that is not one is refused 422 ENGINEERING_CHANGE_CURSOR_INVALID

  Rule: A source the record retained is read by its digest

    @status:unchecked
    @capability:read-retained-sql-source
    Scenario: A retained source is read by its SHA-256
      Given a digest the record names for a SQL object, whose bytes the estate keeps and hash to it
      When a caller reads GET /sfx/v1/engineering/sql-sources/{digest}
      Then the answer is retained-sql-source.v1 with the source as the estate keeps it
      And any other digest answers 404 ENGINEERING_SQL_SOURCE_NOT_FOUND, and one that is not 64 hex characters 422
        ENGINEERING_SQL_SOURCE_INVALID
