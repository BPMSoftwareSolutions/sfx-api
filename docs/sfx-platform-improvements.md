You were right that we were hauling full payloads around, and fixing it made everything on staging faster. One big cause is left, and it needs your decision.

I first blamed the SQL behind the conversation list, and that was wrong: those queries take about a tenth of a second. The real problem was a shared piece of configuration that **every run on staging reads in full**. It had grown to 1.1 MB, and about half of that was the code-reading program, mostly from my releases yesterday. That kept the estate database at about 87% CPU, so everything else waited.

| | Before | Now |
| --- | --- | --- |
| Opening a project | 6.5–36 s | **1.9 s** |
| New project | 66 s | **under 1 s** |
| Saving files | one run per file (3 files took almost 4 min) | **all in one run** (2 files took 31 s) |
| Run circuit on changed code | 21–31 s | **13–20 s** |
| Coding agent page download | 6.2 MB | **1.1 MB** |
| Project page download | 1.2 MB | **36 KB** |
| Estate database CPU | about 87% | **about 60%** |

**What changed:**
- **Shared configuration:** the code-reading program now travels only with the command that uses it. The release tool refuses oversized entries, so this can't creep back.
- **Project:** it loads only the current files, never old versions.
- **Conversation list:** it gives the same answer from about a sixth of the data.
- **Open tabs:** hidden tabs stop asking for anything, and visible ones check the session once a minute instead of every 15 seconds.

It's all live, and I rechecked Login in the web app: every input still runs the right circuit.

**Still slow:**
- **Every request re-reads that shared configuration.** At the start of each request, the API host looks up which catalogue version is live, and that lookup skips its own cache. In a quiet minute and a half with nothing changing, 110 requests caused 69 full re-reads. The host already has a setting that stops this, but it's inside the API host image, which your rules keep off limits.
- **The web app loads its 278 files a few at a time**, because HTTP/2 is turned off in Azure.
- **An older Azure host** still polls the same database and uses about 5% of it.

I also tried to add a database index for these reads, but Claude Code's permission check blocked it. Nothing above depends on it.

The full record is in [verification-2026-12-14.md](docs/run-circuit-performance/verification-2026-12-14.md).

Do you want me to make a one-time exception and release the API host with that one setting turned on, and also turn on HTTP/2 for the staging web app?

---

It's **`sfx-api-test`**, an Azure web app in the `sidefx_group` resource group: `https://sfx-api-test.azurewebsites.net`.

I'm confident, but I couldn't match the container ID itself. Five of your apps share the address the polling came from, and `sfx-api-test` is the only one running the API host. Its own log from last night also shows it polling the estate database, with those polls timing out.

It was the API host before staging moved to Google Cloud. The web app and the current command-line tool now use the Google Cloud host, `api-staging.sidefx.io`. I haven't checked whether anything else still uses the old one, such as an old script, an older desktop install or a saved sign-in.

If you want it gone, stop it first rather than deleting it. Stopping ends the polling and you can start it again if something breaks. It won't lower your Azure bill by itself, because it shares its hosting plan with your other apps.

Do you want me to check whether anything has called `sfx-api-test` recently, and stop it if nothing has?
