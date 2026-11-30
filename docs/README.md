# Mnemon

> *From Greek μνήμων (mnemon) — "mindful, remembering."*

**AI-powered personal knowledge extraction system.** Feed it articles, videos, podcasts, books — get structured, searchable knowledge artifacts framed by your personal context.

Fabric extracts wisdom. **Mnemon remembers it.**

## What It Does

You read an article. Mnemon creates:
- **source.md** — immutable captured content (what you read)
- **extract.md** — structured knowledge (what it means for YOU)
  - Summary, Executive Summary (personalized), Key Ideas (domain-tagged), Connections, Raw Quotes

Every extract is framed by YOUR context — your role, domains, goals. Two people read the same article, get different extracts.

## Quick Start

```bash
# 1. Install the engine (release branch) and put the dispatcher on PATH — full recipes in install.md
git clone --branch release https://github.com/dkushnikov/mnemon.git ~/.local/share/mnemon/engine
mkdir -p ~/.local/bin && ln -sf ~/.local/share/mnemon/engine/bin/mnemon ~/.local/bin/mnemon
export MNEMON_HOME="$HOME/.local/share/mnemon/engine"     # put this (and ~/.local/bin on PATH) in your shell profile

# 2. Create an instance for your vault, check dependencies, install the Claude Code plugin
mnemon init personal --vault ~/path/to/your/vault --default
mnemon doctor
claude plugin marketplace add "$MNEMON_HOME" && claude plugin install mnemon@mnemon

# 3. Build your reader profile (personalizes extractions)
cd ~/path/to/your/vault && claude
# Then say: "Follow mnemon-seed.md"

# 4. Add your first source — from a Claude Code session or the shell
/source-add https://example.com/interesting-article
mnemon add --url https://example.com/interesting-article
```

Time from clone to first extract: **under 15 minutes.** See [install.md](install.md) for the dev-tree layout, a headless node, and running several instances.

## Features

| Feature | Description |
|---------|-------------|
| **7 source types** | Articles, YouTube, podcasts, books, papers, ideas, conversations |
| **Personal context** | Every extract framed by your role, domains, goals |
| **Structured output** | YAML frontmatter + Key Ideas + domain tags = searchable |
| **Immutable sources** | source.md never changes. Re-extract with new context anytime |
| **Local & yours** | Markdown files + git. No cloud, no lock-in |
| **Multiple instances** | One instance per vault — personal and work libraries side by side |
| **Search** | `mnemon search`: grep-style token scan over extracts (each with the title of its video), ranked by rating; a qmd collection can be kept alongside for the qmd CLI (not used by `mnemon search` yet) |
| **Fabric-inspired** | Two-pass extraction, 16-word discipline, anti-sycophancy |

## How It Works

```
You → /source-add URL → mnemon add → knowledge-gateway.sh ─ acquire ─▶ Sources/<revision>/source.md
                                            │              └ extract ─▶ Sources/<revision>/extract.md
                          ~/.config/mnemon/instances/<name>.yaml   claude -p --restricted --tools "" … (structured fields only)
                          reader-context.md                        ~/.local/state/mnemon/vaults/<id>/ (receipts, lock)
                          templates/core/*.md
```

1. **Capture**: the dispatcher resolves the instance and hands the request to the gateway, which fetches the content itself through the capture layer — a direct fetch under one network policy, headless Chrome when the page needs rendering, an external fetcher only when the instance allows it; `defuddle` / `pandoc` / the DOM text, checked against the saved page (`capture.completeness`); `pdftotext` for PDFs; `yt-dlp` / `whisper` for media; `--site` captures a whole site from a reviewed plan, `--depth` folds thin landings — and publishes `source.md` with that text byte for byte, before any model runs ([capture.md](capture.md))
2. **Extract**: the fenced extractor (`claude -p --restricted --tools "" --no-session-persistence --json-schema …`, prompt on stdin, no tools) applies the source type's template with your reader context and returns structured fields; the gateway validates them and publishes `extract.md`. The model never writes a file, and `RESULT:` lines and exit codes come from the files
3. **Store**: `source.md` + `extract.md` in `Sources/YYYY-MM-DD_{hash8}/` (`-2`, `-3`… for further revisions of a resource); a receipt per capture in the vault's ledger under `~/.local/state/mnemon/vaults/<id>/`, every write under the vault lock (one writer per vault). Automated feeders go through `mnemon ingest <dir>` ([inbox.md](inbox.md))
4. **Search**: `/source-search` (= `mnemon search`) scans your library — a grep-style token match over `extract.md` together with the title of its video (`video_title` of `source.md`; optionally the whole `source.md` and `Synthesis/`), ranked by rating then date. The JSON reports `provider: "grep"` (the method that ran) and `configured_provider` (the instance's `search_provider`); no qmd-backed search exists yet — `mnemon doctor` says so once (`qmd-search`) for an instance configured with `qmd`

## Requirements

- **Claude Code** 2.1.296+ (required) — any subscription (Pro, Max, API key); `mnemon fence-probe` once per version records that its `--restricted` fence holds (extraction refuses to run without the record)
- **git**, **bash**, **python3**, **jq**, **shasum** (required) — the engine
- **pyyaml** (Python package, optional) — depth-aware capture (`--depth auto`); without it the depth fold is skipped
- **defuddle** 0.6+ (optional) — the first converter candidate of URL captures (`pandoc` and the DOM text are the others) and depth probing
- **Poppler** (`pdftotext`, `pdfinfo`; optional) — PDF captures; without it a PDF is refused before anything is published
- **pandoc** 3+ (optional) — a converter candidate of URL captures and document conversion on import
- **Google Chrome** or **Chromium** (optional) — the rendered stage of the fetch chain (JavaScript shells, bot walls, `--render`); without it such pages fail as `environment` unless an external fetcher is allowed
- **Firecrawl** / **Jina Reader** keys (optional) — `FIRECRAWL_API_KEY`, `JINA_API_KEY` in the environment, used only with `external_fetch: auto` in the instance config ([capture.md](capture.md))
- **yt-dlp** (optional) — for YouTube transcript extraction, and for the browser lane (`mnemon browser-lane youtube`: `yt-dlp --cookies-from-browser` on the reader's machine when YouTube walls the engine's host; [capture.md §7](capture.md))
- **ffmpeg** / **whisper** (optional) — for audio detection and transcription
- **QMD** (optional) — a hybrid semantic + keyword index for the qmd CLI; required by `mnemon doctor` only when `search_provider: qmd`

`mnemon doctor` checks all of them: a missing required dependency is a `fail`, a missing optional one a `warn` (`deps`, `deps-optional`, `deps-python`, `qmd`); `capture-deps` reports the converter chain's tools with versions, `media-tools` yt-dlp's version and age and the JavaScript runtimes yt-dlp reports it can use (warn past 90 days or without one), `egress` the external-fetch setting and whether each key is set (never the key), `canonical` the identity rules (`canonicalization v3`; a receipt replays under the version it recorded). With `search_provider: qmd` one `warn qmd-search` line says that `mnemon search` still scans with grep (the setting drives the post-capture qmd refresh and the collection check) — the search itself prints no such note. `captures` counts the ledger's failed, extract-failed and integrity-error receipts and the receipts whose files are gone — a failed receipt whose resource a later capture brought in (the same `resource_sha256` or canonical URL) is `resolved` and not counted; `mnemon doctor --list captures` lists every one of them (`<capture_id> <state/error_class> <revision or -> <error>`, tab-separated).

## Commands

In a Claude Code session (the plugin):

| Command | Description |
|---------|-------------|
| `/source-add <url>` | Capture and extract a source |
| `/source-search <query>` | Search your knowledge library |
| `/source-status` | Dashboard: totals, breakdowns, recent |
| `/research-update` | Build or rebuild a `Wiki/` page from its dossiers (the engine's fenced build); `--propose` what the pages need, `apply` one approved rebind, `delete` a vetoed page |
| `/research-ask` | Answer a question from the usable pages' evidential bodies and record the use |
| `/research-synthesize` | Draft the owner's thought as a `seed`/`draft` note, inside the radius |
| `/research-triage` | Map an agent-drafted Synthesis note into its destinations for the owner's verdict |

Each skill runs the installed engine's dispatcher. From the shell, the same and more — `mnemon [--instance <name>] [--config <path>] <command>`:

| Command | Description |
|---------|-------------|
| `mnemon add --url <url> \| --file <path> \| --file-text <path>` (text on stdin) | Capture and extract a source. Flags: `--origin --title --author --source-type --context --intent --session --render --no-render --no-external --site <plan.json\|auto> --depth --recapture --resume --dry-run` ([capture.md](capture.md)). `--file-text` and a plain-text `--file` capture the bytes as they are; `--session <name>` (else `$MNEMON_SESSION`) names the session the capture is made in ([capture.md §17](capture.md#17-texts-and-files----file-text-a-plain-text---file-the-session)) |
| `mnemon site map <url> [--max-pages N] [--include <regex>] [--exclude <regex>] [--out <plan.json>]` | Discover a site's pages and write a reviewable plan for `mnemon add --site` (nothing captured); a regex is searched in the page's path plus `?query`, never the host — `--include` keeps the landing and only the matching pages, `--exclude` then removes, the cap applies last |
| `mnemon search --query <q> [--domain <d>] [--limit <n>] [--include-source] [--include-synthesis] [--include-collections] [--include-wiki [--wiki-limit <n>] [--include-orphans]] [--human]` | Grep-style scan of the library; JSON `mnemon-search/2` on stdout (`provider: "grep"`, `configured_provider: <search_provider>`): every result carries `result_type` (`extract` · `source` · `synthesis` · `collection` · `wiki`) apart from `tier`, the capture tier of a Sources result (`full` · `bookmark`; `null` otherwise), and `status`; the `title` of a Sources result is the revision's title by the index rule (a video by its `video_title`), and the default scan — the extracts — finds a video by the words of that title too (the one field of `source.md` it reads; `--include-source` scans `source.md` whole); `--include-collections` adds `Collections/*.md`; `--include-wiki` adds a separate `wiki` block (its own limit, `updated` desc) of the usable pages — `suppressed`, `unbound`, schema-failed and not-probed pages never, `orphan` pages only with `--include-orphans`, `## Atlas reading` cut from snippets ([specs/2026-10-27-research-interface.md](specs/2026-10-27-research-interface.md)) |
| `mnemon status` | Library dashboard — one `Extracted` (folders with `extract.md`) and the stored `status:` words as a breakdown |
| `mnemon status --brief [--json] [--budget <s>]` | One line of the vault store for a briefing: counters, seeds / drafts with their ages, the data checks' summary (`N fail · N warn · probed a/b`), the research document's (`research: N pages · K fail · M warn`); read-only; the whole run is a worker process killed at `--budget` seconds (default 10), and the line then says `not probed (budget … exceeded)` rather than guess ([specs/2026-10-16-vault-store.md](specs/2026-10-16-vault-store.md)) |
| `mnemon reindex [--no-hand-edit-report]` | Rebuild the vault's `index.md` from `Sources/`, `Collections/`, `Wiki/` and `Synthesis/` — every row regenerated, replaced rows preserved in `_inputs/index-hand-edits-<date>.md` (not the qmd index); a `## Collections` section lists each collection's status, item count and question, a `## Wiki` section each page's kind, revisions, dossiers and `updated`, both through the research reader |
| `mnemon triage list [--status …] [--json]` · `dismiss <rev> [--why …]` · `restore <rev>` · `promote <rev> [<add flags>]` | The bookmark queue: current `tier: bookmark` revisions with their derived status; `dismiss` stores the judgement about a resource on its latest revision (any tier), `promote` captures a card in full ([capture.md](capture.md) §15) |
| `mnemon research update --page <name> --kind <kind> --collection <dossier>… [--reason <why>] [--recusal on\|off] [--dry-run] [--json]` | Build or rebuild a `Wiki/` page from a recorded package — the supporting dossiers, the charter and every item's `source.md` — in the extractor's fence; validated by the research reader, published as one file with its prints (`based_on`, `inputs`, `body_sha256`); an unchanged package is a no-op, a hand-edited page is never overwritten ([research.md](research.md)) |
| `mnemon research update --propose [--collection <dossier>] [--page <name>]` · `apply <id> --by <who>` · `delete <page>` | Read-only proposals (a stale page → a rebind of the dossier line, a rebuild, a delete); one approved rebind applied; a suppressed or orphan page removed with its incoming links rewritten |
| `mnemon research ask --task-id <id> --question <q> [--collection …] [--page …] [--domain <d>] [--limit <n>] [--json]` · `--record --page <name> --outcome used\|not-used\|no-page` | The usable pages' evidential bodies with their locators (never `## Atlas reading`), journaled per task; the use recorded afterwards |
| `mnemon research synthesize --name <note> --status seed\|draft [--from-page <name>] < body.md` | A `Synthesis/` note with `drafted_by`, written only while the charter's radius holds; never `stable` |
| `mnemon research triage --propose [--note <name>]` | The fragment map of every agent-drafted note, oldest first (read-only) |
| `mnemon audit` | Archive audit |
| `mnemon audit --canonical` | Folders whose URLs coincide under the current canonicalization (v3; read-only, nothing merged) |
| `mnemon audit text-mismatch [--cited] [--all-url] [--json] [--timeout <s>]` | Text mismatch candidates: pre-contract url revisions (no completeness record, not bookmarks) whose `source.md` lines are not found in the text their retained raw converts to now — one class per revision (`match`, `mismatch` with the share and three lines, or `unprobed:` no raw · no eligible lines · converter unavailable · raw unreadable); `--cited` only the cited ones, `--all-url` every url revision with a raw; JSON `mnemon-text-mismatch-audit/1`. A candidate, not a finding: converter drift and old selection rules produce one too. Read-only, no fetch ([capture.md §16](capture.md#16-text-mismatch-audit--is-the-body-of-an-old-capture-its-pages-text)) |
| `mnemon init <name> --vault <path> [--archive <dir>] [--collection <name>] [--search-provider grep\|qmd] [--reader-context <path> \| --reader-context-path <path>] [--charter <path>] [--writer-host <host>] [--default]` | Create an instance and scaffold its vault (`Sources/`, `Collections/`, `Synthesis/`, `_meta/`, the Guide, `Templates/Collection.md`, `Templates/Wiki.md`; never overwrites). `--reader-context` copies a profile into the vault, `--reader-context-path` references one in place; with neither, an existing `_meta/reader-context.md` or `reader-context.md` in the vault is used |
| `mnemon doctor [--json]` | Check dependencies and instance health |
| `mnemon doctor --data [--json] [--list <check>]` | The engine checks plus the 19 vault store checks — `store/…` (integrity, identity, index, supersedes, archive, completeness, ledger, status vocabulary, context, extract consistency, guide version), `data/…` (thin bodies, arXiv abstracts, stubs, rating scale, reader context), `human/…` (ratification, seeds, queues) — then the research document's 10 checks `research/…` (collections, collection-age, wiki-schema, wiki-binding, wiki-stale, wiki-inputs, wiki-evidence, wiki-orphan, wiki-budget, index: the collection schemas and the derived states of the wiki pages); `fail` = a managed-schema or graph violation, an unbound or vetoed page, `warn` = a legacy mismatch, a stale derivative or a threshold passed, `not probed` is said as such; tool problems are diagnostics apart from the checks (`doctor/radius-parse`, `doctor/error`, `doctor/budget`); nothing is fixed. `--json` embeds both documents (`data`: `mnemon-doctor-data/1`, `research`: `mnemon-doctor-research/1`); a research fail joins the exit 1. `--list <check>` (e.g. `thin`, `data/thin`, `research/wiki-binding`) prints every item of one check, tab-separated ([specs/2026-10-16-vault-store.md](specs/2026-10-16-vault-store.md), [specs/2026-10-27-research-interface.md](specs/2026-10-27-research-interface.md)) |
| `mnemon config get <key> \| keys \| path \| list \| dump` | Inspect configuration; `keys` prints the one key table (name, type, default) of [capture.md §12](capture.md#12-configuration) that the loader, `bin/lib_config.py` and the dispatcher share |
| `mnemon release [--dry-run] [--now] [--drain-timeout <s>] [--rollback <ref>]` | Maintainers: lock → drain → fast-forward `main` → `release` → smoke → push; `--rollback` resets the engine under the same lock |
| `mnemon version` | Engine version, branch, commit and root |
| `mnemon ingest <inbox-dir> [--dry-run] [--only <id>] [--limit N] [--max-attempts N] [--retry <id>] [--json]` | Capture the `mnemon-envelope/1` files of a directory, one result record per envelope ([inbox.md](inbox.md)) |
| `mnemon fence-probe` | Probe the extractor fence and the image reader's fence of the installed Claude Code (six real `claude` runs: ≈ $0.20 for probes 1–5, about one cent for probe 6) and record a pass for its version, with the sixth probe's own verdict beside it — once per version; the sixth probe gates image captures alone |
| `mnemon scan \| monitor` | Reserved (program phase 4) |

## Configuration

**Instances.** One per vault: `~/.config/mnemon/instances/<name>.yaml` — flat YAML with `vault_path`, `reader_context_path`, `archive_dir`, `search_provider`, `qmd_collection`, `default_model`, the media settings and the capture keys of [capture.md](capture.md#12-configuration) (`external_fetch`, the timeouts, the caps) — written by `mnemon init`; `~/.config/mnemon/default` names the default instance. The engine selects an instance in this order — an explicit selection always outranks an inherited one:

1. `--config <path>` (dispatcher or gateway flag)
2. `--instance <name>` (dispatcher or gateway flag)
3. `$MNEMON_CONFIG`
4. `$MNEMON_INSTANCE`
5. `./mnemon.yaml` in the working directory
6. `~/.config/mnemon/default`

Conflicts fail closed with exit 2: `--config` together with `--instance` on one command line; `$MNEMON_CONFIG` and `$MNEMON_INSTANCE` both set unless they agree (the same file, the file declares `instance: <name>`, or `MNEMON_INSTANCE=adhoc` next to a path). `MNEMON_INSTANCE=adhoc` on its own and an instance name without a file are errors too, never a silent fallback to the default. The dispatcher resolves once and exports the pair `MNEMON_CONFIG=<file>` + `MNEMON_INSTANCE=<name>` to the command, so a child that resolves again lands on the same file; `mnemon config dump` shows the pair and `MNEMON_CONFIG_SOURCE` (which selector won). Selectors are global options — `mnemon add --instance x` is refused, write `mnemon --instance x add`.

Claude Code sessions select an instance by putting `"env": {"MNEMON_INSTANCE": "<name>"}` into the vault's `.claude/settings.json`. The legacy single file `~/.config/mnemon/mnemon.yaml` keeps working with a warning.

**`reader-context.md`** — Who you are, what domains you care about, your current goals. Lives in the vault (`reader_context_path`) and personalizes every extraction.

## Templates

Mnemon ships 7 extraction templates in `templates/core/`:

| Template | For | Special Features |
|----------|-----|-----------------|
| `article.md` | Web articles, blog posts | Two-pass IDEAS→INSIGHTS extraction |
| `video.md` | YouTube videos | Transcript-based, format-value note |
| `podcast.md` | Podcasts, audio content | Speaker attribution, signal-to-noise |
| `book.md` | Books (notes/highlights) | Central Thesis, framework extraction |
| `paper.md` | Academic papers | Methodology Note, evidence grading |
| `idea.md` | Quick thoughts, insights | Lightweight, connection-focused |
| `conversation.md` | Meetings, discussions | Decisions, Action Items sections |

All templates follow the Fabric-inspired format: IDENTITY → STEPS → OUTPUT INSTRUCTIONS → INPUT.

## The capture contract (phase 1)

Until 2026-09 the model was the copy path: it fetched URLs with WebFetch, wrote `source.md` and reported `RESULT:` lines in its own words — paraphrased, truncated and summarized sources shipped with `status=extracted`. The capture contracts of [`specs/2026-10-15-capture-contracts.md`](specs/2026-10-15-capture-contracts.md) replace that. What holds now:

- **The gateway acquires and publishes; the model only extracts.** `bin/capture-fetch.py` fetches under the engine's one network policy (direct → rendered → external, [capture.md](capture.md); the acquisition path never runs `curl` — `bin/lib-archive.sh`, the backfill tool for pre-contract folders, is the one remaining `curl` user, outside acquisition), `defuddle` / `pandoc` / the DOM text / `pdftotext` / `whisper` produce the capture-text, and `source.md` is published with that text byte for byte (`capture.text_sha256` in its frontmatter, the raw retained in `archive_dir` or the vault's state raw store) before the extractor runs. The extractor is `claude -p --restricted --tools "" --permission-prompts none --strict-mcp-config --no-session-persistence --json-schema …` with the prompt on stdin: no tools, no file writes, no session transcript; it returns structured fields that the gateway validates and publishes as `extract.md`.
- **`RESULT:` lines and exit codes come from the files.** `status=extracted` means `source.md` and `extract.md` are in place; `captured` means the source is published and the extract is not (exit 4, `mnemon add --resume <revision>` finishes it); `failed` means nothing was published (exit 1); `integrity-error` means a published `source.md` is missing or was edited (exit 1, operator). Content above `extract_inline_max_bytes` (400,000 bytes) is extracted in parts and merged under one budget (the capture layer, below: `extraction: chunked` in `extract.md`); only a text that cannot be split within `extract_max_parts` is refused as `unsupported-size`, the capture retained. There is no file-reading mode: the extractor never receives a path.
- **Captures are idempotent and resumable.** Every capture gets a receipt in the vault's ledger (`~/.local/state/mnemon/vaults/<id>/captures/`); a feeder replays with `--capture-id`, a resource already captured answers `skipped-duplicate`, a crash resumes from the receipt. Every write happens under the vault lock (one writer per vault); `mnemon doctor` shows the lock, the ledger and the fence.
- **Automated feeders use the inbox.** They never call the gateway: `mnemon ingest <dir>` consumes `mnemon-envelope/1` files with one result record per envelope — [inbox.md](inbox.md).
- **The fence is gated per Claude Code version.** `mnemon fence-probe` records that `--restricted` holds for the installed version; without a record extraction exits 3 before publication (exit 4 after). Run it after every Claude Code update.

### The capture layer (phase 2)

Phase 1 said what was published; the capture layer of [`specs/2026-10-15-capture-layer.md`](specs/2026-10-15-capture-layer.md) says whether it is the page. The operator's guide is [capture.md](capture.md); in short:

- **Completeness is a diagnostic, not a gate.** Three converters (`defuddle`, `pandoc`, the DOM text) are checked against a reference projected from the saved raw; `capture.completeness` is `complete` (every substantial line with its word boundaries, every heading, every table and code block kept), `partial` (with `missing_lines`, `glued_lines`, `headings_missing` and an inventory), `blocked` (a paywall teaser: the text before the wall) or `unknown` (nothing to check against — PDFs, media, plain text). `capture.acquisition` records what the fetch got (`ok`, `thin`, `js-shell`, `bot-wall`, `login`, `paywall`, …), so "complete" never claims more than the conversion. A sanitizer runs before the check and counts its repairs.
- **Site capture from a reviewable plan.** `mnemon site map <url>` writes a plan (roles, include/exclude decisions, reasons, robots); `mnemon add --url <landing> --site plan.json` (or `--site auto`) captures the included pages into one hashed bundle, one source for the landing resource, with a disposition per page in `folded_sources:` and `site_pages: "<converted>/<included>"`; the aggregate is `complete` only when every included page converted complete.
- **One network policy; egress is explicit.** Every request the engine makes — the direct fetch, the site mapper, the depth helpers, arXiv metadata, URL PDF and audio — goes through one policy (public addresses only, pinned connections, five redirects, a 20 MB cap, no cookies, credentials or proxies). The chain is direct → rendered (headless Chrome) → external (Firecrawl / Jina, only with `external_fetch: auto` and keys in the environment, only after a bot wall, a 403 or a JavaScript shell), and `capture.egress: external` says when a vendor fetched the page. Nothing in it goes past a login, a paywall or a rate limit. The browser's own requests and the media tools are named boundaries outside the policy.
- **Canonical identity, arXiv, YouTube.** New URL captures carry `canonical_url:` (version 3: tracking parameters, the ad-click and analytics parameters of Google Ads, LinkedIn, Segment and HubSpot, plain fragments and — on X and Substack — the share parameters dropped, everything else kept; v1 and v2 stay callable for replays) as their identity; phase-1 folders are found through the same lookup and replay under their own receipts; `mnemon audit --canonical` lists duplicates and merges nothing. arXiv URLs resolve to the paper and capture the pinned version's full text; YouTube captions are chosen by the video's language, whisper last, and the receipt's media metadata is authoritative on a replay.
- **Deadlines with owners; chunked extraction under one budget.** `acquire_timeout`, `render_timeout`, `site_timeout`, `transcribe_timeout`, `convert_timeout` each have one owner that kills its process group on expiry and reports `timeout` with the stage (exit 124). An acquisition owner's timeout (the first four) is retryable — a later run may get the page; a conversion timeout (`convert_timeout`: `stage: convert`) is **not** retryable — a page that cannot be converted in the budget will not convert on a retry either, the raw stays published, and `mnemon add --resume` after raising `convert_timeout` is the way back ([capture.md](capture.md) §8). The vault lock is never held by a hung tool. Capture-text above `extract_inline_max_bytes` is split at headings, extracted in parts and merged, every call debited from `extract_max_usd` (`extraction: chunked`, `parts: N` in `extract.md`).
- **Index rows are regenerated.** `mnemon reindex` rebuilds every row from the files, appends `index_note:` of `extract.md`, derives `⤳ superseded by` from `supersedes:` in `source.md`, and preserves every replaced row in `_inputs/index-hand-edits-<date>.md` before `index.md` is replaced (`--no-hand-edit-report` skips that); a row that only gains its `⤳ superseded by` marker is not a replaced row.

## Project Structure

```
mnemon/
├── .claude-plugin/
│   └── marketplace.json       # marketplace "mnemon" → plugins/mnemon
├── bin/
│   ├── mnemon                 # dispatcher — the single entry point
│   ├── knowledge-gateway.sh   # capture + extraction behind `mnemon add` (lib-capture.sh: receipts, raw store, source.md)
│   ├── extract-run.py, extract-publish.py   # the fenced extractor run and the validating publisher of extract.md
│   ├── mnemon-ingest.py       # the inbox consumer behind `mnemon ingest`
│   ├── capture/               # the capture layer: policy, fetch chain, resolve, convert, sanitize, check, site
│   ├── capture-fetch.py, capture-text.py, capture-site.py, canonical-audit.py
│   ├── vault-lock.py, fence-probe.sh
│   ├── mnemon-config.sh       # config loader
│   └── media-extract.py, kb-*.py, archive-audit.py, importers/
├── plugins/mnemon/            # Claude Code plugin: /source-add, /source-search, /source-status
├── templates/core/            # 7 extraction templates
├── protocols/                 # Schema and convention docs
├── vault-template/            # Scaffold copied into a new vault
├── docs/                      # Documentation (install.md, capture.md, inbox.md, specs/)
├── tests/                     # test_*.sh suites; run-suites.sh runs them all (--both: current + legacy toolchain; --jobs N: N at once)
└── setup.sh                   # Deprecated one-shot installer — use `mnemon init`
```

## License

[MIT](../LICENSE)

## Author

Maintained by [@dkushnikov](https://github.com/dkushnikov).
