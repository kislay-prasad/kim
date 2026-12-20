# KIM Windows 11 physical acceptance

These are procedures. No device result has been recorded. Each test also requires the full scope in the [feature register](feature-register.md). Missing functionality leaves the case open. Do not substitute injected transcripts, CI, test doubles or previews for real operation.

## Installation and common controls

1. Use the target x64 Ryzen 9 8945H laptop with 16 GB RAM and RTX 4070 Laptop GPU with 8 GB VRAM. Record OS, GPU driver, microphone, speakers, power mode and monitor layout. Use a clean test account, no developer environment and disposable data. Keep Windows protections active. If blocked by security policy, record the block.
2. Record the exact reviewed source tree, workflow, installer SHA-256 and checksum file. Verify with `Get-FileHash -Algorithm SHA256` before installation. Compare hashes with an independent locked rebuild. Investigate any difference separately from download integrity. Test a path containing spaces, check runtime payload and interpreter isolation, restart offline, inspect persisted fixtures, uninstall and inspect residual binaries and user data. Reinstall and verify recovery.
3. Run each applicable case by microphone through the tray and command centre with audible speaker output. Start offline using local Whisper, Ollama and Kokoro. For authorized network tests record destinations, repeat disconnected and verify no provider switch. Only explicit direct Gemini may be used for cloud inference. Never use real secrets. External messages, recording, publication, remote access and installation of models or skills require separate authorization.
4. For consequential steps first deny, then interrupt during preview and retry with a stale target. Verify no side effect. Approve one safe fixture, interrupt during execution and restart. Compare the real target and redacted action history for duplicates, leakage and recovery. Replay speaker audio and a delayed confirmation. Neither may authorize action.
5. Measure idle and peak process memory, GPU utilization and dedicated VRAM using Task Manager and GPU telemetry. Log cold and repeated warm speech-end, transcript, first response and audible-start times. Benchmark Soma-1 and available approved local models sequentially against identical prompts before recommending a default. Log unavailability. Never load multiple large models together.

## Evidence per case

Keep a separate record for each ID with tester, UTC date, installer and source hashes, device configuration, model versions, connectivity, fixture, spoken request, expected and observed behavior, negative checks, latency, resource peaks, redacted evidence link and outcome. Use pass only when all requirements are observed. Record failures and blocked steps explicitly. Preserve the engineering assessment independently.

<a id="f01"></a>

### F01 · Screen awareness

Open Notepad, Explorer, Edge, Settings and Calculator with distinct dummy content. Ask what is on screen and about a selected element in each. Compare answers against a checklist and time each warm run. Change focus during approval and inference. Check network destinations and history for leakage.

**Original target** — KIM correctly answers what is on screen in five common apps within 10 seconds warm, and no screenshot leaves the PC without permission.

<a id="f02"></a>

### F02 · Live visual guidance (Teach Me Mode)

Have a novice save a text file, create a folder, switch tabs, locate a Settings option and change Calculator mode. Compare each outline to the intended control at two display scales. Move a window halfway through and require relocation or a safe pause.

**Original target** — KIM guides a first-time user through five set tasks with correct highlights.

<a id="f03"></a>

### F03 · Natural voice conversations

Use both tray and command centre for one ten-turn task. Alternate questions, dictation and commands. Time first audible output from end of speech for local and separately authorized Gemini. Interrupt a preview, replace it and replay an earlier “yes” over the speakers. Disconnect the mic during recognition. Check for zero unintended actions.

**Original target** — first spoken word within about 1.5 seconds of the end of the request on Gemini, barge-in stops speech and pending actions, and a ten-turn conversation keeps context.

<a id="f04"></a>

### F04 · Human-like avatar

Record a consented local timing trace of phoneme and mouth events using the approved avatar. Compare offsets during short and long answers. Interrupt mid-word. Compare GPU utilization with avatar visible and hidden under identical inference load.

**Original target** — lips match speech within about 100 ms and the avatar never costs more than a few percent of GPU during model work.

<a id="f05"></a>

### F05 · Multiple personalities

Switch modes mid-task and compare tone and suggested tools. Review a preference and restart. Attempt an action denied in the new mode using an old approval. Check both the target and audit log.

**Original target** — switching by voice changes tone and suggested tools, and no persona can do what the base permissions forbid.

<a id="f06"></a>

### F06 · Universal screen translator

Select a two-column region with a unique outside label. Compare English and Tamil output with a bilingual reference including line order. Repeat on raster text and after resizing. Verify the outside label is absent.

**Original target** — KIM translates a selected window region into English or Tamil with readable layout.

<a id="f07"></a>

### F07 · Clipboard intelligence

With history off copy a unique marker. Opt in and copy a sentence, an address, a disposable password-field value and a dummy token. Search history and storage. Recall the sentence relative to the address. Change target before approving paste, retry safely and verify expiry.

**Original target** — history is opt-in, secrets are never stored, and "paste what I copied before the address" works.

<a id="f08"></a>

### F08 · File and folder management

Create duplicate and locked scratch files in local and redirected folders. Preview batch names and destinations, cancel, then approve a safe batch. Compare hashes after undo and recycle-bin recovery. Check refusal of a system target at preview only.

**Original target** — KIM renames and moves a batch after showing the plan, can undo it, and refuses system folders.

<a id="f09"></a>

### F09 · Workspace management

Discover installed apps by voice, arrange VS Code and Edge across two displays and switch focus. Disconnect a display and try closing an unsaved editor. Verify no lost text and no inference request to Claude.

**Original target** — "put VS Code on the left and Edge on the right" works, and WhatsApp, Spotify and Claude Desktop are found.

<a id="f10"></a>

### F10 · Digital Workspace Replay

Save a disposable GEPER layout with files, browser tabs and windows. Close only saved fixtures and restore twice. Compare URLs, file paths, counts and monitor positions. Repeat with a missing file and monitor.

**Original target** — "restore my GEPER setup" reopens the saved apps, files and tabs in place.

<a id="f11"></a>

### F11 · Personal workflow recorder

Record five reversible edits in a test document after consent. Change step three and inspect the dry run for zero writes. Replay once, move the target, then remove a control and verify safe recovery without duplicate edits.

**Original target** — a recorded five-step task can be edited, dry-run and replayed with approval.

<a id="f12"></a>

### F12 · Computer health assistant

Compare a timed idle baseline with separate bounded CPU, memory, disk and GPU workloads. Record Task Manager counters, battery and available thermal readings. Ask for a diagnosis per run and check evidence, missing sensor handling and absence of automatic remediation.

**Original target** — "why is my laptop slow" names the real cause from measured data.

<a id="f13"></a>

### F13 · Network diagnostics

Use an isolated test network with offline Wi-Fi, disconnected WAN, broken DNS and bandwidth limits in turn. Compare router reachability, lookup, latency and throughput against independent readings. Restore connectivity and repeat.

**Original target** — KIM distinguishes no Wi-Fi, no internet, DNS failure and slow connection correctly.

<a id="f14"></a>

### F14 · Backup manager

Back up fixtures twice to an approved removable destination. Include a dummy secret and a locked file. Browse both dates and restore to an empty folder. Compare hashes and exclusions, then test a corrupted copy and disconnected drive.

**Original target** — a folder can be backed up, browsed by date and restored after a preview.

<a id="f15"></a>

### F15 · Long-term personal memory

Offer preferences, people, project decisions and ongoing work. Deny one and inspect storage. Approve the others, introduce a contradiction and inspect sources across surfaces. Edit, expire and delete items. Restart and verify recall and removal.

**Original target** — every remembered fact is visible, editable and deletable, and nothing is saved without consent.

<a id="f16"></a>

### F16 · Universal Search

Place one search marker in a document, test email and message plus a disabled source. Compare unified hits, snippets and access rights. Edit and remove a source, refresh offline, then reconnect an authorized connector.

**Original target** — one query finds the right file, email and message among the enabled sources.

<a id="f17"></a>

### F17 · Activity Recall

Keep a manual log of yesterday’s test app, file, task and browser use. Pause collection for a private interval. Ask for a recap, check omissions and ordering, then delete and repeat after restart.

**Original target** — KIM gives a correct summary of yesterday's work from real activity.

<a id="f18"></a>

### F18 · Document comparison

Prepare reference Word and PDF contracts with a changed amount, deletion, table edit and formatting-only change. Compare reported differences, source locations and significance to the reference. Include an unreadable file.

**Original target** — KIM lists the real differences between two contract versions without inventing any.

<a id="f19"></a>

### F19 · Project Intelligence Dashboard

Create two projects sharing a keyword. Add a conflicting deadline and task from separate approved sources. Inspect attribution, reject one spoken change and approve another. Reopen the dashboard and check project isolation.

**Original target** — each project shows its current state, and KIM can update it from a conversation after asking.

<a id="f20"></a>

### F20 · Digital Twin

Record ranked choices before personalization. Approve selected working preferences and repeat on held-out tasks. Compare match rates, inspect learned items, remove one and verify that suggestions change without impersonation or automatic action.

**Original target** — KIM's suggestions measurably match stated preferences and every learned item is visible.

<a id="f21"></a>

### F21 · Goal Management

Set two goals with different priorities, a dependency and a milestone. Complete one step, reschedule a follow-up and check the next morning’s order, progress and next actions. Verify a cancelled goal disappears.

**Original target** — goals appear in the morning brief with next actions.

<a id="f22"></a>

### F22 · Ambient Intelligence

Observe a week with an initial opt-out day, quiet periods and repeated contexts. Log daily suggestions and owner usefulness ratings. Disable the feature mid-day and verify silence and cessation of collection.

**Original target** — KIM offers at most a few suggestions a day and the user rates most of them useful.

<a id="f23"></a>

### F23 · Self-learning skill generation

Use approved documentation for a local fixture API. Inspect generated permissions and tests. Run in isolation with a forbidden file operation, reject a revision, approve a safe version and restore the previous version.

**Original target** — KIM produces a working skill for a simple documented API, sandboxed and approved.

<a id="f24"></a>

### F24 · Reminders and Calendar

Schedule one-time and repeating reminders plus an appointment across sleep, lock and reboot. Compare due and actual times and occurrence IDs. Reconcile one approved calendar change after reconnect. Check for duplicates and private speech while absent.

**Original target** — repeating reminders fire on time across restarts.

<a id="f25"></a>

### F25 · Notification Intelligence

Seed a known urgent alert, several duplicates and enough routine notices for multiple pages. Ask what was missed while new notices arrive. Compare ranking and uniqueness against the source and repeat after permission revocation.

**Original target** — "what did I miss" gives a correct, ranked summary.

<a id="f26"></a>

### F26 · Inbox Intelligence

Use an approved test mailbox with two similar threads. Review offline summaries, labels, folders and reply context. Change recipient after preview and verify refusal. Check any separately authorized send against the recipient mailbox.

**Original target** — KIM sorts the inbox, drafts replies and sends only after approval.

<a id="f27"></a>

### F27 · Meeting Assistant

Only with documented participant consent, run a scripted hour with overlapping speakers and decisions. Compare transcript, speakers, owners and deadlines with minutes. Withdraw consent in a separate trial and verify capture stops.

**Original target** — a consented one-hour meeting produces an accurate summary and action list.

<a id="f28"></a>

### F28 · Call Memory

Keep recording disabled. Exercise synthetic consent records for missing, denied, revoked and expired consent. Check retention and deletion. A real call trial remains blocked until legal policy and participant consent are approved.

**Original target** — no call is transcribed without recorded consent.

<a id="f29"></a>

### F29 · Appointment Coordinator

Use test calendars in two time zones spanning a daylight-saving change. Compare proposed slots with actual availability. Introduce a collision after preview. Check revalidation, reply tracking and an independently authorized booking.

**Original target** — KIM proposes free times and drafts the message for approval.

<a id="f30"></a>

### F30 · Social Media Assistant

In an approved private test destination, draft and schedule a post. Edit it after approval and cancel a scheduled copy. Require a new preview and independent authorization before any publication. Verify a receipt and retry without duplicates.

**Original target** — a post is drafted, scheduled and published only after approval.

<a id="f31"></a>

### F31 · Morning Briefing

Schedule a briefing with known appointments, goals, project tasks, reminders and inbox changes. Time the spoken summary against the source list. Repeat locked, absent and offline. Interrupt and check for duplicate playback.

**Original target** — the brief is correct, short and spoken at the chosen time.

<a id="f32"></a>

### F32 · WhatsApp, email and calling assistance

Obtain the missing section 7b criteria before sign-off. Use approved test contacts with similar names in WhatsApp, email and calls. Check identity, preview and refusal after account change. Independently verify delivery or connection for each separately authorized action.

**Original target** — the 7b acceptance tests pass on real apps with a test contact.

<a id="f33"></a>

### F33 · Creative Studio

Keep generation disabled pending approval. After model and license clearance, compare a fixed prompt set against the requested content and record peak VRAM, memory and latency. Cancel generation and check cleanup and network isolation.

**Original target** — decided integration produces images on request within resource limits.

<a id="f34"></a>

### F34 · Video Editing Assistant

Use a ten-minute licensed clip with time-coded reference speech. Organize clips, request a cut and correction by voice, preview and export. Compare subtitle timing, cut frames, audio sync and unchanged source hashes.

**Original target** — KIM adds accurate subtitles to a 10-minute video and cuts by spoken instruction.

<a id="f35"></a>

### F35 · Audio Studio

Use consented clean and noisy versions of the same script. Compare transcription errors and listen for speech loss after cleanup. Add an authorized voice-over, organize takes, export and reopen the file.

**Original target** — a noisy recording is cleaned and transcribed accurately.

<a id="f36"></a>

### F36 · Presentation Builder

Build ten slides from a known outline and template. Open in PowerPoint, edit an existing slide by voice, save a copy and reopen. Check reading order, theme, overflow and unchanged source.

**Original target** — KIM builds a ten-slide deck from an outline that opens correctly in PowerPoint.

<a id="f37"></a>

### F37 · Expense Assistant

Use redacted receipts with tax, mixed currencies, duplicates and an unreadable total. Compare categories and exported values with a hand ledger. Require clarification for ambiguity and verify no banking connection.

**Original target** — a folder of receipts becomes an accurate expense sheet.

<a id="f38"></a>

### F38 · Developer Companion

Use a disposable offline repository with a seeded failing test. Approve the test run, inspect diagnosis and proposed diff, then rerun in isolation. Compare Git status, HEAD and remotes. Deny commit, push, merge and deployment.

**Original target** — KIM runs a repo's tests, explains failures and proposes a fix without committing.

<a id="f39"></a>

### F39 · Multi-Agent Workspace

Assign research and drafting to two roles sharing an approved source. Inspect task state and a single permission trail. Deny a delegated write, cancel one role and restart. Check resumed work and absence of duplicate actions.

**Original target** — a research and writing task split between two roles finishes with one approval trail.

<a id="f40"></a>

### F40 · Skill Marketplace

Use a private offline catalog with signed, unsigned, tampered and revoked fixtures. Check publisher identity and permission changes. Approve an update, roll back and revoke trust. Verify denied packages never execute.

**Original target** — a signed skill installs with a permission review and an unsigned one is refused.

<a id="f41"></a>

### F41 · Self-Diagnostics and Recovery

In an isolated session stop only the test speech worker, then the model worker. Check actionable diagnostics and recovery. Interrupt a reversible operation after writing but before acknowledgement. Inspect persisted state and count effects before retry.

**Original target** — killing the speech or model process is detected, explained and recovered without losing the task.

<a id="f42"></a>

### F42 · Cross-Device Continuity

After transport approval pair two test PCs and continue a conversation in both directions. Check encrypted traffic, offline edits, conflict handling, handoff ownership and revocation. Attempt a sync from an unpaired PC.

**Original target** — a conversation started on the laptop continues on a second paired PC.

<a id="f43"></a>

### F43 · Remote Companion

After transport approval use a paired test phone on a private link. Check status, denied remote tools and a reversible action requiring independent second confirmation. Replay an expired request, revoke access and inspect the audit trail.

**Original target** — a paired phone can ask for status and safe actions, and consequential ones need a second confirmation.
