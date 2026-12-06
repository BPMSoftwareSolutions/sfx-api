# The owner's record, 2026-12-06.
#
# What this file is: the behavior of apply-estate-sql-change, the API catalog's capability for changing the estate's SQL
# objects, written as Gherkin. Nothing implements it yet. The sources are:
# - the owner's directions of 2026-12-06, quoted below;
# - the estate's own change route as read through the API on 2026-12-06: apply-engineering-change runs a retained source
#   through analysis.engineering_change_apply, which refuses a source over 131,072 characters and refuses its own
#   revision by its refused-token scan, because its source names the tokens it refuses; install-engineering-revision
#   (read through GET /sfx/v1/ontology/declarations/install-engineering-revision, 200, 180,122 bytes) is a workflow over
#   apply-engineering-change and shares its bound;
# - read-capability-details.feature, whose repair (286,292 characters) the estate's route refused.
#
# Status tags:
#   @status:not-built      the owner's direction requires it; nothing implements it yet
#
# Terms:
#   SQL change             a revision of one estate SQL object (a procedure, function or view), named by the object and the
#                          digest of its revised source
#   preflight              the change run and rolled back, answering what it would do, with nothing kept
#   refused token          a statement form a SQL change may not contain: logins, users, grants and denials, server
#                          configuration, command shells, backups and restores, database drops, DBCC and msdb

@project:sfx-api
@approved:2026-12-06
Feature: An estate SQL change is made cleanly through the API's catalog
  As the owner or an engineer changing an estate SQL object
  I want one catalog capability, invoked through the API, to apply a SQL change with its preflight, commit and read-back
  So that no SQL change is made by an ad hoc script, a migration file outside the API, or a route that cannot change itself

  The owner's directions of 2026-12-06:
  "The whole point of having the declarative API capability catalog is so that we no longer need to build adhoc SQL CRUD
  operations"
  "The capability catalogue should provide everything we need to make SQL changes cleanly via the API"
  "sfx-embody is no longer relevant in our architecture."

  Settled from those directions:
  - The capability is the API's, published in its catalog, like the maintenance screens' backends; it is invoked through
    the API by a signed-in caller and leaves a retained run.
  - It applies one SQL change: the object, the digest of its current source (read back first, so a change made since is
    refused) and the revised source.
  - It keeps the governance the estate's route has: a preflight before any commit, the refused tokens, one transaction,
    a read-back that the installed definition's digest is the revised source's, and the run as the record.
  - Its bound is its own, set for the estate's largest object, not the estate installer's 131,072 characters, and the
    refused-token rule is applied to the change, not to the capability's own definition.

  How it reaches the estate's database, read on 2026-12-06: a run on this host can make a declared change, but every
  kernel boots with declaredChangeMode "preflight" (deploy/kernel-host*.json), so the change is rolled back. The commit
  is the host's governed change (governed-estate-change.feature): a declared change commits only in a run of a
  capability the host declares governed, started by a principal that declaration authorizes. This capability is one of
  them. Its preflight runs on any worker and keeps nothing.

  Rule: A SQL change is applied only after its preflight, and read back

    @status:not-built
    @capability:apply-estate-sql-change
    Scenario: A revised procedure is applied and read back
      Given an estate procedure, the digest of its installed source, and a revised source within the bound
      When a signed-in caller applies it, first as a preflight and then as a commit
      Then the preflight answers what the change would do and keeps nothing
      And the commit installs the revised source and reads back the installed definition with the revised source's digest

    @status:not-built
    @capability:apply-estate-sql-change
    Scenario Outline: A SQL change that is not clean is refused before anything runs
      When a signed-in caller applies a change with <defect>
      Then the run answers REFUSED with <code> and the estate is unchanged

      Examples:
        | defect                                              | code                         |
        | a refused token in the revised source               | SQL_CHANGE_TOKEN_REFUSED     |
        | a current digest other than the installed source's  | SQL_CHANGE_BASE_MOVED        |
        | a commit with no preflight of the same change       | SQL_CHANGE_PREFLIGHT_MISSING |
        | a revised source over the bound                     | SQL_CHANGE_TOO_LARGE         |

  Rule: The details reading's repair is the first change made this way

    @status:not-built
    @capability:apply-estate-sql-change
    Scenario: The details reading's repair is applied through the catalog
      Given the repair of analysis.read_capability_details, 286,292 characters (read-capability-details.feature)
      When it is applied through apply-estate-sql-change
      Then every declaration the details read refused for having no execution operation is read
