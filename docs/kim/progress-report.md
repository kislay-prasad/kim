# KIM progress report · 23 December 2026

**No feature has evidence of full engineering completion. No feature has recorded acceptance on the target laptop.** KIM can already handle parts of many spoken requests. For example, it can preview a backup restore and check for a changed destination. It can also search local files, exported email subjects and message transcripts alongside saved app totals in one approved request.

| Engineering status | Areas | Decision rule |
|---|---:|---|
| Complete | 0 | The integrated workflow meets the full product scope, including permissions, failure handling and representative verification. |
| Partial | 39 | A useful subset runs. The [register](feature-register.md) identifies the missing steps for each area. |
| Missing | 2 | F42 and F43 lack the defining operation. Local previews and denial tests earn no credit for that operation. |
| Blocked | 2 | F28 requires a consent policy. F33 requires an approved image generation path. Adjacent work is documented separately. |

Physical acceptance is a separate measure. **0 verified, 43 unverified** means the audit found no qualifying device records. It does not imply 43 failed tests. Engineering classifications would remain unchanged if a basic device demonstration passed tomorrow.

## Scope and traceability

The latest integration for this update is [`4c003a9`](https://github.com/kislay-prasad/kim/commit/4c003a92657e9ecfec673c4d8a05350404e01bf8), which contains #182 and #184 through #197. This update reconciled merge status, CI, the installer and the affected features. It did not repeat the line-by-line audit of all 43 areas, so the status counts are unchanged. The earlier line-by-line comparison used [the merge of #161](https://github.com/kislay-prasad/kim/commit/f0faf5df306682cb51a217e3a40921d271141ee0) on `kim/desktop-local-policy`. This is the integrated development branch. [Main at audit time](https://github.com/kislay-prasad/kim/commit/44fb4f31f37fa3a54d7cb042fb1ebc2a2e6d07f0) is a separate snapshot. The original register's SHA-256 is `fcda3eb611690369423ea2ba98b9a98c6840f79deee8c749503e09b8352d3070`.

All 43 titles, tiers and acceptance targets match the supplied register. Each ID links to its evidence, gap, next engineering step and original acceptance target. The audit follows the KIM user path. Inherited OpenUltron utilities, test doubles and proposed changes alone cannot establish a working integration. PR references are selected history. Source links establish what was present at audit time.

| ID | Feature | Tier | Engineering | Windows 11 device |
|---|---|---|---|---|
| [F01](feature-register.md#f01) | Screen awareness | Core | Partial | Unverified |
| [F02](feature-register.md#f02) | Live visual guidance (Teach Me Mode) | Advanced | Partial | Unverified |
| [F03](feature-register.md#f03) | Natural voice conversations | Core | Partial | Unverified |
| [F04](feature-register.md#f04) | Human-like avatar | Experimental | Partial | Unverified |
| [F05](feature-register.md#f05) | Multiple personalities | High Priority | Partial | Unverified |
| [F06](feature-register.md#f06) | Universal screen translator | High Priority | Partial | Unverified |
| [F07](feature-register.md#f07) | Clipboard intelligence | Core | Partial | Unverified |
| [F08](feature-register.md#f08) | File and folder management | Core | Partial | Unverified |
| [F09](feature-register.md#f09) | Workspace management | Core | Partial | Unverified |
| [F10](feature-register.md#f10) | Digital Workspace Replay | Advanced | Partial | Unverified |
| [F11](feature-register.md#f11) | Personal workflow recorder | Advanced | Partial | Unverified |
| [F12](feature-register.md#f12) | Computer health assistant | Core | Partial | Unverified |
| [F13](feature-register.md#f13) | Network diagnostics | High Priority | Partial | Unverified |
| [F14](feature-register.md#f14) | Backup manager | Advanced | Partial | Unverified |
| [F15](feature-register.md#f15) | Long-term personal memory | Core | Partial | Unverified |
| [F16](feature-register.md#f16) | Universal Search | High Priority | Partial | Unverified |
| [F17](feature-register.md#f17) | Activity Recall | High Priority | Partial | Unverified |
| [F18](feature-register.md#f18) | Document comparison | High Priority | Partial | Unverified |
| [F19](feature-register.md#f19) | Project Intelligence Dashboard | High Priority | Partial | Unverified |
| [F20](feature-register.md#f20) | Digital Twin | Experimental | Partial | Unverified |
| [F21](feature-register.md#f21) | Goal Management | High Priority | Partial | Unverified |
| [F22](feature-register.md#f22) | Ambient Intelligence | Advanced | Partial | Unverified |
| [F23](feature-register.md#f23) | Self-learning skill generation | Experimental | Partial | Unverified |
| [F24](feature-register.md#f24) | Reminders and Calendar | Core | Partial | Unverified |
| [F25](feature-register.md#f25) | Notification Intelligence | High Priority | Partial | Unverified |
| [F26](feature-register.md#f26) | Inbox Intelligence | High Priority | Partial | Unverified |
| [F27](feature-register.md#f27) | Meeting Assistant | Advanced | Partial | Unverified |
| [F28](feature-register.md#f28) | Call Memory | Advanced | Blocked | Unverified |
| [F29](feature-register.md#f29) | Appointment Coordinator | Advanced | Partial | Unverified |
| [F30](feature-register.md#f30) | Social Media Assistant | Advanced | Partial | Unverified |
| [F31](feature-register.md#f31) | Morning Briefing | Core | Partial | Unverified |
| [F32](feature-register.md#f32) | WhatsApp, email and calling assistance | Core | Partial | Unverified |
| [F33](feature-register.md#f33) | Creative Studio | Experimental | Blocked | Unverified |
| [F34](feature-register.md#f34) | Video Editing Assistant | Experimental | Partial | Unverified |
| [F35](feature-register.md#f35) | Audio Studio | Advanced | Partial | Unverified |
| [F36](feature-register.md#f36) | Presentation Builder | High Priority | Partial | Unverified |
| [F37](feature-register.md#f37) | Expense Assistant | Advanced | Partial | Unverified |
| [F38](feature-register.md#f38) | Developer Companion | High Priority | Partial | Unverified |
| [F39](feature-register.md#f39) | Multi-Agent Workspace | Advanced | Partial | Unverified |
| [F40](feature-register.md#f40) | Skill Marketplace | Future | Partial | Unverified |
| [F41](feature-register.md#f41) | Self-Diagnostics and Recovery | Core | Partial | Unverified |
| [F42](feature-register.md#f42) | Cross-Device Continuity | Future | Missing | Unverified |
| [F43](feature-register.md#f43) | Remote Companion | Future | Missing | Unverified |

## Integrated state at `4c003a9`

Every review listed as pending in the previous report is now on `kim/desktop-local-policy`. Git ancestry confirms the final head of #182 and of each review from #184 through #197. That includes #185, #192 and #193, which were merged through intermediate branches. [#197](https://github.com/kislay-prasad/kim/pull/197) was missing from the previous report and adds a one-minute health monitor for F12. No reviews were open at this snapshot.

| Check | Result at `4c003a9` |
|---|---|
| [Hosted CI](https://github.com/kislay-prasad/kim/actions/runs/50926998683) | All 13 jobs passed. Linux 3.11 and 3.12 each reported 11,294 passed and 90 skipped. The primary Windows 3.12 and 3.13 suites each reported 1,079 passed and one skipped. |
| Semgrep in the same run | Full scan ran 222 rules on 1,154 files and the differential scan ran 200 rules on four files, both with zero findings. The blocking control detected both intentional violations. |
| Local Linux rerun, Python 3.12 | The 11 Python test files covering these changes reported 553 passed and 12 skipped. Eleven skips need Windows or a pinned container image. One needs the optional `faster_whisper` package. |
| Local frontend rerun, Node 22.24.0 | TypeScript passed. 259 tests passed in 40 files. |
| [Windows x64 package](https://github.com/kislay-prasad/kim/actions/runs/50926998593) | Build, download verification and hosted install, restart and uninstall passed. See the installer section below. |

Hosted runners, simulated devices and injected transcripts do not establish microphone, speaker, GPU or laptop behavior.

### Online model services

**Owner decision, 23 December:** online chat services are allowed as an opt-in. Each is off until the owner turns it on, KIM shows when a chat is online, and it never switches to one silently. This replaces the earlier rule that limited chat models to local Ollama and direct Gemini.

The change is in review in [#198](https://github.com/kislay-prasad/kim/pull/198). It is not yet integrated or tried on the laptop, and no live request was sent to any service.

| Behaviour in #198 | Automated evidence and limit |
|---|---|
| OpenAI, Anthropic, Google Gemini, OpenRouter, Atlas Cloud, MiniMax and DeepSeek chat requests are refused while off, even with a saved key | [`test_online_services.py`](../../tests/server/test_online_services.py) covers the direct router and the cloud engine with dummy keys. |
| An online chat from the main screen gets the typed conversation only, with no local agent or PC tools, saved memory or persona files | Tested on the streaming route with a fake service. Earlier turns of the same conversation are sent, including local replies. |
| OpenAI image generation, transcription and speech need the OpenAI switch | Unit tests. |
| Switches sit in Settings and the model picker, and the chat box shows an online or off notice | Frontend tests. The Settings switches were also clicked in a Linux browser against a local backend. |

Not covered by the switches:

| Finding | Evidence and limit |
|---|---|
| Choosing Gemini in voice chat still works without the Gemini switch | It is its own explicit choice on the Voice Mode screen. |
| Research agents under `agents/hybrid` create their own provider clients | No default configuration selecting them was found. |
| Separately configured LiteLLM, NIM or custom endpoints | Selecting one is a deliberate setup step. |
| An OmniRoute engine remains | [`openai_compat_engines.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/src/ultron/engine/openai_compat_engines.py) defines it. No default configuration selecting it was found. |
| Telegram voice replies try online Edge TTS first | [`telegram.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/src/ultron/channels/telegram.py) calls [`ultron_voice.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/src/ultron/ultron_voice.py) before local Kokoro. Edge TTS is still an unresolved owner decision. This needs the Telegram channel to be configured. |
| `render.yaml` describes a public OpenAI-backed server | The file enables automatic deployment. No evidence of an active deployment was found. |

## Changes since the first audit

- **F16 moved from missing to partial.** [Local export search](local-search.md) can locate matches across three export folders and retained app totals in one approved query. The integration still lacks a persistent index and live connectors. [#134](https://github.com/kislay-prasad/kim/pull/134) closed when its base branch was removed. Its [replacement #136](https://github.com/kislay-prasad/kim/pull/136) adds app-name search. Say “Search local files and activity for Excel” and review the request before confirming.
- **F17 gained deletion controls.** Pause tracking and say “clear my activity history.” Only “confirm” deletes the reviewed app totals. Clearing the records invalidates pending searches. App totals alone cannot reconstruct yesterday’s work.
- **F21, F24 and F31 gained follow-up commands.** Users can hear later goals and reminders and request a one-time copy of a goal step. Copied reminders survive subsequent edits to the goal.
- **F01, F03, F06 and F41 gained local model checks.** Startup rejects an empty voice endpoint or a mismatch in scheme, host or port. Use the same host spelling even for loopback addresses. Their test coverage does not establish full runtime isolation.

## What changed through #142

- **F03** · [Spoken help](https://github.com/kislay-prasad/kim/pull/141) covers eight topics. “Voice commands for search” gives two examples without running a search. Test with an approval pending and confirm that asking for help leaves the change unsaved.
- **F19 and F31** · [Project updates](https://github.com/kislay-prasad/kim/pull/140) skip entries without a task or deadline. Say “Read project updates before project three” to continue below project 3. Changes to lower-numbered projects appear on the next request.
- **F31** · [Morning notices](https://github.com/kislay-prasad/kim/pull/142) require a saved schedule or explicit `ULTRON_BRIEF_TIME` configuration. Only the generic notice is scheduled. Test a locked session, an idle desktop, a restart before pickup and a wake after noon. Confirm that no private content plays automatically.

## Integrated changes since #142

- **F03** · [Tray cancellation](https://github.com/kislay-prasad/kim/pull/146), [microphone loss](https://github.com/kislay-prasad/kim/pull/147) and [playback echo filtering](https://github.com/kislay-prasad/kim/pull/148) address interrupted sessions. On Windows, disconnect the selected microphone or switch from the tray to the command centre with a request pending. Check that neither a delayed transcript nor speaker playback can approve it.
- **F24** · [Private reminders](https://github.com/kislay-prasad/kim/pull/143) wait for an active desktop and preserve the original due time. Test a repeating reminder across sleep and verify that an alert ten minutes late appears silently after unlock.
- **F25** · [Source selection](https://github.com/kislay-prasad/kim/pull/144) separates “Review Windows notifications” from “Review queued reminders.” Confirm each independently and revoke access during review. [Later pages](https://github.com/kislay-prasad/kim/pull/151) require a fresh approval. “Read notifications page two” reviews the combined ranking. A new alert can move an item to a different page.
- **F12** · [Slowdown checks](https://github.com/kislay-prasad/kim/pull/152) compare three CPU and memory readings. Ask “Why is my laptop slow?” during a known workload. Compare readings with Task Manager and repeat after the workload ends.
- **F24 and F29** · [Rescheduling](https://github.com/kislay-prasad/kim/pull/154) preserves the original duration. Say “Reschedule appointment one to tomorrow at ten fifteen AM.” Cancel first and verify nothing moved. On a second attempt, change the original appointment before confirming and check that KIM refuses the stale request.
- **F29** · [Guest availability](https://github.com/kislay-prasad/kim/pull/155) narrows a draft using local times in one request. Try “Draft a meeting proposal tomorrow for thirty minutes, they are free from ten AM to noon.” The result leaves the calendar unchanged and sends nothing. A period before “they are free” is supported since [#156](https://github.com/kislay-prasad/kim/pull/156).

## Approval and packaging work since the #157 audit

[Tool and action rechecks](https://github.com/kislay-prasad/kim/pull/158) and [stop and expiry checks](https://github.com/kislay-prasad/kim/pull/159) are integrated. Verify a mode change during approval and a stop during permission lookup. Neither should dispatch a pending action.

After #161 the integration gained #162, #170, #171, #169, #168, #166 and the #165 acceptance procedures. GitHub closed #164, #167 and #173 when their bases disappeared. Reviews continued as #168, #169 and #174 respectively. The integration then gained #172, #174, #175, #176, #177, #179, #178 and #181. The table records status at this snapshot.

| Change and status | Local evidence and remaining boundary |
|---|---|
| Integrated [#160 Windows x64](https://github.com/kislay-prasad/kim/pull/160) | 23 deployment checks passed locally. Hosted installation and removal passed on both the PR and the integrated build. Physical acceptance and independent build reproducibility remain open. |
| Integrated [#161 Reminder audio](https://github.com/kislay-prasad/kim/pull/161) | 201 frontend tests passed with simulated recording boundaries. Real speaker echo remains unverified. |
| Integrated [#162 Preview receipts](https://github.com/kislay-prasad/kim/pull/162) | 207 Python and 196 frontend tests passed. In-process HTTP and synthetic audio clients cover replaced previews and stale confirmations. Physical interruption remains open. |
| Integrated [#163 Screen privacy](https://github.com/kislay-prasad/kim/pull/163) | 201 Python tests passed, one User32 case skipped. Simulated revocation and window changes. Changes between samples can go undetected. |
| Integrated [#168 Focused controls](https://github.com/kislay-prasad/kim/pull/168) | 217 Python tests passed, one User32 case skipped. Simulated accessibility controls and selections. Real application coverage, task context and grounded follow-ups remain open. |
| Integrated [#166 Tray playback](https://github.com/kislay-prasad/kim/pull/166) | 88 Python tests passed, one SAPI case skipped. Retires pending turns on input overflow or speech failure. The 1.5 second guard can reject early replies. Measure on physical speakers. |
| Integrated [#169 Clipboard recall](https://github.com/kislay-prasad/kim/pull/169) | 176 Python tests passed. Explicit saves expire after ten minutes or session stop. Approved search and relative recall refuse ambiguity. Clipboard I/O was simulated. Secret detection is heuristic. Passive monitoring and confirmed paste remain open. |
| Integrated [#170 Local tray services](https://github.com/kislay-prasad/kim/pull/170) | 250 Python tests passed with three Windows-only skips. Checks startup, port collisions and proxy isolation. Compatibility checks do not authenticate a local service. |
| Integrated [#171 Window questions](https://github.com/kislay-prasad/kim/pull/171) | 219 focused Python tests passed, one User32 skip. The initial question and window identity expire after one minute. Each follow-up needs a fresh approved image. Synthetic vision results cannot establish real answer quality. |
| Integrated [#172 Packaged WebView](https://github.com/kislay-prasad/kim/pull/172) | 156 focused Python and 202 frontend tests passed. The launch credential is scoped to the main Windows WebView and a running managed backend. In-process HTTP probes cover stale credentials and incorrect origins. Actual WebView2 remains unverified. |
| Integrated [#174 Notepad paste](https://github.com/kislay-prasad/kim/pull/174) | Two approvals cover the saved text and the final insertion. The first hosted native test failed on Python 3.12 and 3.13. `fded082` adds independent text readback and explicitly tests truncation. Both [hosted Windows jobs](https://github.com/kislay-prasad/kim/actions/runs/50757210278) passed with the correction. Real Notepad remains unverified. |
| Integrated [#175 Local dictation](https://github.com/kislay-prasad/kim/pull/175) | 195 focused Python and 217 frontend tests passed. A voice-window draft keeps commands literal, supports pause and editing, and discards on close. Real recognition and microphone switching remain open. |
| Integrated [#176 Microphone handoff](https://github.com/kislay-prasad/kim/pull/176) | 245 Python passed, two skipped and 206 frontend passed. Server takeover invalidates old tray audio before its next poll. Independent backend processes and shared chat context remain open. |
| Integrated [#177 File changes](https://github.com/kislay-prasad/kim/pull/177) | 312 Python passed, four skipped. Temporary files and simulated Windows moves cover target replacement, cancellation, lost permission and undo. Verify sharing locks on Windows. A final path swap during the OS call remains possible. |

### Voice and security verification through #181

| Review | Behavior and limits |
|---|---|
| Integrated [#179](https://github.com/kislay-prasad/kim/pull/179) | At the 20-second cutoff KIM pauses input. Stale recognition expires after 15 seconds. Local simulated tests passed. Measure the cutoff and latency with real speech. |
| Integrated [#181](https://github.com/kislay-prasad/kim/pull/181) | A weather or search preview identifies Open-Meteo or Bing. Only “confirm” authorizes the reviewed query. The local mode rejects pending online approvals. Results stay out of model history. The legacy brief directs users to request live data separately. Tests used synthetic responses. Live availability remains unknown. |
| Integrated [#182](https://github.com/kislay-prasad/kim/pull/182) | This restores [#180](https://github.com/kislay-prasad/kim/pull/180) at `746642b` after the parent branch disappeared. Chat capture uses local Whisper, returns editable text and drops late callbacks. Local Kokoro read-aloud requires tray handoff. The current installer includes these changes. |

An isolated checkout containing the integrated application code plus [#182](https://github.com/kislay-prasad/kim/pull/182) passed 2,274 selected Python tests with 120 skipped and 928 warnings. TypeScript and 233 frontend tests passed. The local differential and full scans initially flagged the low-level HTTPS client. After the transport change in `d710968`, differential Semgrep checked 27 files and full Semgrep checked 1,145 files with zero findings. The control found both intentional violations. No rules or exceptions changed.

On Windows, test dictation while the tray has an approval pending, interrupt during transcription and repeat after sleep. For chat, switch conversation before a transcript arrives and verify the destination draft stays unchanged. Stop playback if the shared service disconnects. For online lookups use disposable text, cancel the preview and verify no query leaves the computer. Any live transmission needs separate permission.

### Core assistant changes through #197

These reviews are integrated. The counts below were recorded per review before merging. [#185](https://github.com/kislay-prasad/kim/pull/185) depends on [#184](https://github.com/kislay-prasad/kim/pull/184). [#192](https://github.com/kislay-prasad/kim/pull/192) depends on [#191](https://github.com/kislay-prasad/kim/pull/191). [#193](https://github.com/kislay-prasad/kim/pull/193) depends on [#189](https://github.com/kislay-prasad/kim/pull/189). The current installer contains all of them.

| Review | Change and local verification |
|---|---|
| [#184](https://github.com/kislay-prasad/kim/pull/184) `44e1c18` | Recheck foreground handle, process, unlocked desktop and permission around screen access. 279 passed and one skipped. |
| [#185](https://github.com/kislay-prasad/kim/pull/185) `ee90a38` | Answer questions about one approved selection using local Ollama. Recheck the selection and control identity before returning the answer. 330 passed and one skipped. |
| [#186](https://github.com/kislay-prasad/kim/pull/186) `6774013` | Require the packaged WebView credential even when callers omit Origin or claim a development port. A standalone tray encountering the private service stops. Offline probes passed across two Linux processes. An older test used a dictionary without duplicate-header support. Switching the fixture to Starlette Headers preserved its assertion. The expanded focused suite passed 221 tests. |
| [#187](https://github.com/kislay-prasad/kim/pull/187) `f3a7ffc` | Require fresh recording after the 1.5-second playback tail. Rotate only in quiet and allow immediate stop or refusal. Incoming notices stay silent during approval. TypeScript and 236 frontend tests passed. |
| [#188](https://github.com/kislay-prasad/kim/pull/188) `721323c` | Bound microphone handoff even during a stalled desktop credential request. Recheck the eight-second reservation against elapsed and wall time. TypeScript and 230 frontend tests passed. |
| [#189](https://github.com/kislay-prasad/kim/pull/189) `0381281` | Prepare only the next sentence while speaking. Abort stalled synthesis and stop on missing audio. TypeScript and 229 frontend tests passed, including a synthetic 100-sentence reply. |
| [#190](https://github.com/kislay-prasad/kim/pull/190) `fa09db5` | Close the tray guard gap after dequeue. Purge failed, interrupted or expired SAPI playback and retire the review. 267 tests passed and one skipped. |
| [#191](https://github.com/kislay-prasad/kim/pull/191) `a467c76` | Recheck unlocked desktop and current mode before returning clipboard text. Check expiry across sleep and clock rollback before reuse. 210 passed and two skipped. |
| [#192](https://github.com/kislay-prasad/kim/pull/192) `ea163f8` | Confirm a one-minute collection of up to five new Notepad text copies. Verify source PID before requesting data, editor identity and session before retention. 235 passed and two skipped. The worker cancellation test uses a real thread with a simulated Windows clipboard. |
| [#193](https://github.com/kislay-prasad/kim/pull/193) `be1cb72` | Measure time from detected silence through audio scheduling or a system voice start event. The voice window keeps the last result in memory. TypeScript and 232 frontend tests passed. |
| [#194](https://github.com/kislay-prasad/kim/pull/194) `9bb31e6` | Create a reviewed folder under local Documents or Downloads, move one file into it and undo that move. Redirection is refused for these destinations. 336 passed and five skipped. |
| [#195](https://github.com/kislay-prasad/kim/pull/195) `5422fb9` | Review a monitor by number, then verify its identity and work area before moving both windows. Recheck desktop access and approval through workspace restore. 206 passed and two skipped. |
| [#196](https://github.com/kislay-prasad/kim/pull/196) `06ec874` | Replace termination of matching processes with one WM_CLOSE for a reviewed foreground window. Check ownership, process start, handles, dialogs and authorization. 217 passed and one skipped. |
| [#197](https://github.com/kislay-prasad/kim/pull/197) `715e1a9` | Collect 12 health samples over one approved minute, then report them on request. Discard readings on stop, lock or mode change. 189 passed. |

**Hosted CI.** [#182](https://github.com/kislay-prasad/kim/pull/182) passed all 13 [CI jobs](https://github.com/kislay-prasad/kim/actions/runs/50814949842). Each Linux job passed 11,147 tests with 88 skips. Each Windows job passed 939 with one skip. Full Semgrep checked 1,145 files and differential checked 10 with zero findings. The control caught both violations.

The [#182 ARM64 validation](https://github.com/kislay-prasad/kim/actions/runs/50814949309) passed with release and publishing steps skipped. [#184](https://github.com/kislay-prasad/kim/pull/184) passed [CI](https://github.com/kislay-prasad/kim/actions/runs/50815651281) with 11,163 passed and 88 skipped per Linux job and 955 passed and one skipped per Windows job. Full and differential Semgrep reported zero findings over 1,143 and three files respectively. Both intentional violations were detected.

For [#185 CI](https://github.com/kislay-prasad/kim/actions/runs/50816378539), both Linux jobs passed 11,180 tests and skipped 88. Both Windows jobs passed 972 and skipped one. Full and differential scans returned zero findings across 1,143 and four files respectively. The control caught both violations. These are individual job results.

The [#186 Windows 3.12 run](https://github.com/kislay-prasad/kim/actions/runs/50817370590/job/156831295165) found another dictionary fixture in the oversized voice upload test. `d622d84` uses Starlette headers and preserves both the HTTP 413 assertion and the failure on excess reads. The expanded local selection passed 229 tests. Hosted verification of the corrected revision is separate.

The later [#186 Linux run](https://github.com/kislay-prasad/kim/actions/runs/50819249183) exposed an HTTP client mismatch. Starlette returned an httpx2 response to a test of the httpx tray. At `6774013` the test carries the real ASGI status, response body and headers into an httpx response. All 229 focused tests passed locally. The earlier [hosted x64 check](https://github.com/kislay-prasad/kim/actions/runs/50819249898) verified installation, offline launch credential checks, memory, backup, restart and uninstall on the temporary PR merge revision `0f6e739`. This installer excludes other pending reviews.

**Additional hosted results.** Each count is per matrix job. Both Python versions agreed on each platform. Full and differential Semgrep returned zero findings on each of these runs. The control detected both intentional violations.

| PR and CI | Linux passed / skipped | Windows passed / skipped | Full / differential files |
|---|---:|---:|---:|
| [#187](https://github.com/kislay-prasad/kim/actions/runs/50817174525) | 11,147 / 88 | 939 / 1 | 1,143 / 4 |
| [#188](https://github.com/kislay-prasad/kim/actions/runs/50817699760) | 11,147 / 88 | 939 / 1 | 1,143 / 2 |
| [#189](https://github.com/kislay-prasad/kim/actions/runs/50818295128) | 11,147 / 88 | 939 / 1 | 1,145 / 3 |
| [#190](https://github.com/kislay-prasad/kim/actions/runs/50818705424) | 11,151 / 88 | 943 / 1 | 1,143 / 1 |
| [#192](https://github.com/kislay-prasad/kim/actions/runs/50819928834) | 11,184 / 88 | 976 / 1 | 1,144 / 4 |
| [#193](https://github.com/kislay-prasad/kim/actions/runs/50820687571) | 11,147 / 88 | 939 / 1 | 1,147 / 5 |
| [#194](https://github.com/kislay-prasad/kim/actions/runs/50821357911) | 11,169 / 89 | 962 / 1 | 1,144 / 3 |

**Local combined verification.** Applied #182 through #187 to `69105cb` in a disposable checkout. After the fixture correction, 2,316 selected Python tests passed with 120 skipped and 928 warnings. TypeScript and 245 frontend tests passed. A full scan timed out on one voice page rule in the first run. The unchanged blocking policy passed on rerun with zero findings from 222 rules on 1,145 files, including all 139 tracked frontend TypeScript and TSX files. Differential Semgrep checked 18 files with zero findings. The negative control blocked both fixtures. Adding frontend-only #188 to the combined checkout passed TypeScript and 251 frontend tests. These checks use simulated devices and services. They do not measure speech quality or timing on the laptop.

**Combined checkout through #192.** Applied #182 through #192 locally to `69105cb`, including #186 at `d622d84` and the earlier documentation revision `6c70a5d`. The server, voice ID, security, KIM deployment and local selection tests passed 2,365 cases with 120 skips and 928 warnings. TypeScript and 256 frontend tests passed. Ruff passed from the checkout root and verified formatting for 1,532 files. Full Semgrep ran 222 rules on 1,148 files, including all 141 tracked frontend TypeScript and TSX files. Differential Semgrep ran 221 rules on 26 files. Both returned zero findings and no scan errors. The control detected both intentional violations. That checkout had no physical acceptance or installer result.

**Combined checkout through #196.** Applied the review diffs locally over `69105cb` with #183 at `e80a107` and #186 at `6774013`. Selected Python tests passed 2,420 with 122 skipped. TypeScript and 259 frontend tests passed, as did Ruff checks, formatting and the offline session, backup and redacted memory probes. Full Semgrep ran 222 rules across 1,153 files with zero findings. Differential ran 221 rules across 37 files with zero findings. Both seeded violations blocked as expected. This Linux run includes test doubles. The [#191 Windows failure](https://github.com/kislay-prasad/kim/actions/runs/50819189409/job/156836978119) timed out in a PowerShell alias probe. A hosted retry was requested. Checks for #186, #191, #195 and #196 were still pending when this was recorded. [#191 CI](https://github.com/kislay-prasad/kim/actions/runs/50890878781) later passed at `ea47084`, and the integrated run above covers all four.

**Windows follow-up.** Select disposable text, ask for a summary, switch windows before confirmation and verify refusal. Change the selection during inference and check that the answer is withheld. Repeat with a password field and a locked desktop. With a harmless action pending, play back a recording of the prompt, try an immediate “sure,” then cancel and check the action log. Test a fresh confirmation after silence. Suspend during capture, then verify the previous audio cannot authorize an action. Measure speech end, transcription, first reply and audible playback separately.

**Clipboard device procedure.** Use a disposable Notepad document with unrelated dummy text already on the clipboard. Say “Start clipboard history in Notepad” and cancel once. Try again and say “confirm.” Copy “Blue bicycle” and then “demo@example.org” with a pause. Ask “Is clipboard history on?” and “Stop clipboard history.” Search for the original unrelated item and verify it was excluded. Request the item before the address, then review and confirm paste into a separate empty Notepad editor. Check the text and native undo. Repeat with lock, a second process, a protected clipboard format, a simulated secret and rapid copies. Report missed events separately. Clear the history and verify that no item can be recalled.

**Folder and window checks.** Use a disposable user profile. Say “Create a folder called Travel in Downloads.” Cancel, retry, then approve. Find a disposable file and say “Move file one to folder Travel in Downloads.” Check the destination and native file identity. Review “Undo file change” and verify the original contents. Try a redirected root and a locked file. Arrange VS Code and Edge on display two, disconnect that monitor after the preview, and confirm that KIM refuses the stale layout. Repeat with a different scale factor. Finally use a disposable unsaved Notepad document, request close, cancel once and then confirm. Verify the user alone controls any save dialog.

### Earlier combined verification through #177

An isolated checkout applied #172 `db72977`, #174 `fded082`, #175 `acf1e0e`, #176 `3656453` and #177 `14e1dcf` to `e687383` without merging. The selected Linux suite passed 2,248 tests with 120 skipped and 928 warnings. TypeScript and all 220 frontend tests passed. No physical microphone, installed WebView, real Notepad or target GPU measurement was involved.

[Hosted CI for #172](https://github.com/kislay-prasad/kim/actions/runs/50755449735) passed 10,998 tests with 85 skipped per Linux job and 835 with one skipped per Windows job. Full Semgrep ran 222 rules on 1,135 files. Differential Semgrep ran 221 rules on four files. Both found zero issues. The blocking control detected two intended findings. [ARM64 packaging](https://github.com/kislay-prasad/kim/actions/runs/50755449746/job/156621833138) passed. These results apply to #172 at `39055db`. Its separate [x64 probe](https://github.com/kislay-prasad/kim/actions/runs/50755449790) failed when the Windows event loop created a loopback socket pair. The Linux reproduction using Python’s fallback socket pair failed before the change and passed both restart phases at `db72977`. All 24 local packaging tests passed, including detection of a caught connection attempt. The [new Windows run](https://github.com/kislay-prasad/kim/actions/runs/50758727616) passed, followed by the integrated installer check below.

On the laptop, leave an approval pending in the tray, start Dictate in the voice window and speak “yes” and “send it.” Verify literal text, no dispatched action, pause on service loss and no late action after recovery. Next verify an empty Notepad target, a focus change and a locked disposable file. Keep these separate from the [43 individual procedures](windows-acceptance.md).

### Earlier combined verification

An isolated checkout applied the seven implementation changes over #161 without merging. The tested heads for #162, #166, #168, #169, #170, #171 and #172 were `2a44d0d`, `0045c6c`, `b1d63e3`, `1f7cfa6`, `075d7f5`, `82f791e` and `39055db`. The selected Linux suite passed 2,201 tests with 117 skipped and 928 warnings. TypeScript and 205 frontend tests passed. These tests include synthetic devices and injected transcripts. Hosted checks are separate.

[The earlier #167 Windows run](https://github.com/kislay-prasad/kim/actions/runs/50698368964/job/156441320080) timed out during the PowerShell Store alias test. [Replacement #169](https://github.com/kislay-prasad/kim/actions/runs/50698866242) passed with the same head. No timeouts or test gates changed.

### Current x64 test installer

[Download the unsigned test artifact](https://github.com/kislay-prasad/kim/actions/runs/50926998593/artifacts/17491509965) before its scheduled expiry on 28 December 2026. The [Windows run](https://github.com/kislay-prasad/kim/actions/runs/50926998593) built integration commit `4c003a92657e9ecfec673c4d8a05350404e01bf8`, which includes every change through #197. Use this build for laptop acceptance.

| File | SHA-256 |
|---|---|
| KIM_1.0.1_x64-setup.exe | `1127da8e23c844af466d93393ded4b639e46213f8924ae7924dae895d58639f9` |
| Artifact ZIP | `278034b15f8c08f680153e1b5cbc730e745c376f914b01aa656bce990fe25123` |

The [build job](https://github.com/kislay-prasad/kim/actions/runs/50926998593/job/157209506690) recorded 14,622 runtime files. The [download check](https://github.com/kislay-prasad/kim/actions/runs/50926998593/job/157218021828) matched both hashes. A [hosted Windows runner](https://github.com/kislay-prasad/kim/actions/runs/50926998593/job/157218100025) verified install, restart and uninstall. This covers one unsigned build, without an independent rebuild comparison or a physical laptop test. The version number is the same as the earlier build, so compare hashes before installing.

### Earlier x64 test installer through #181

[Download the unsigned test artifact](https://github.com/kislay-prasad/kim/actions/runs/50768763792/artifacts/17423694695) before its scheduled expiry on 28 December 2026. The [Windows run](https://github.com/kislay-prasad/kim/actions/runs/50768763792) built integration commit `69105cb024d4e0e9d76fbe1ccaaa66654083c972`. This build includes the WebView session changes and excludes #182.

| File | SHA-256 |
|---|---|
| KIM_1.0.1_x64-setup.exe | `08b518debec27f0c583379dd5998de2f792a544421d430a27062ec700f565b2c` |
| Artifact ZIP | `b73eb5a68371251c6e51a7c662b4856fb6125c371c4757cec16592d98117c448` |

The [archive check](https://github.com/kislay-prasad/kim/actions/runs/50768763792/job/156665940557) matched 14,617 runtime files and verified AMD64 binaries. The [download check](https://github.com/kislay-prasad/kim/actions/runs/50768763792/job/156673798119) verified both hashes. A [fresh hosted Windows runner](https://github.com/kislay-prasad/kim/actions/runs/50768763792/job/156673952956) installed the package, checked the launcher and runtime, ran isolated offline memory and backup probes across a process restart, uninstalled and verified the test database remained unchanged. This covers one build, without signing, independent rebuild comparison or a physical laptop test.

## Integrated CI through #181

All 13 jobs passed in [run 50768763658](https://github.com/kislay-prasad/kim/actions/runs/50768763658). Linux 3.11 and 3.12 each reported 11,147 passed and 88 skipped. The primary Windows 3.12 and 3.13 suites each reported 939 passed and one skipped. Full Semgrep ran 222 rules across 1,143 files. Differential Semgrep ran 200 rules on three files. Neither reported findings. The blocking control detected both intentional violations. Version totals overlap. These checks do not measure laptop performance.

## Historical evidence through #161

The local and hosted CI rows cover the pinned revision. Package checks have separate build identifiers. The package checks identify their own earlier builds. Tests with simulated desktop APIs and injected transcripts cannot establish physical presence, audible delivery or microphone performance.

| Evidence | Observed result | Boundary |
|---|---|---|
| Fresh Linux Python 3.12 run | 2,116 passed, 117 skipped, 928 warnings, zero failures or errors | Selected server, security, local startup and KIM deployment tests including temporary files and databases. Device, model and transport fixtures simulate many dependencies. |
| Fresh frontend run on Node 24.22.3 | 201 passed, zero skipped | TypeScript checking also passed. Tests include simulated microphone loss and playback echo. No physical microphone or WebView session. |
| [Integrated CI](https://github.com/kislay-prasad/kim/actions/runs/50698821982) | All 13 jobs succeeded, including lint, Rust and security | Integration through #161. |
| Hosted Linux [3.11](https://github.com/kislay-prasad/kim/actions/runs/50698821982/job/156446123253) and [3.12](https://github.com/kislay-prasad/kim/actions/runs/50698821982/job/156446123223) | Each reported 10,989 passed, 85 skipped | Suites overlap across versions and with the local run. |
| Hosted Windows [3.12](https://github.com/kislay-prasad/kim/actions/runs/50698821982/job/156446123171) and [3.13](https://github.com/kislay-prasad/kim/actions/runs/50698821982/job/156446122805) | Primary suite on each reported 835 passed, 1 skipped | Additional subsets overlap. Hosted runners cannot establish target hardware behavior. |
| [Full Semgrep](https://github.com/kislay-prasad/kim/actions/runs/50698821982/job/156446123174), [differential](https://github.com/kislay-prasad/kim/actions/runs/50698821982/job/156446123163) and [blocking control](https://github.com/kislay-prasad/kim/actions/runs/50698821982/job/156446123444) | Full scan covered 1,135 files with zero findings, including [all 134 tracked TypeScript and TSX sources](https://github.com/kislay-prasad/kim/pull/149) under `frontend/src`. Differential checked three files with zero findings. The control detected the expected Python and TSX violations. | Rule results cannot establish provider isolation or authorization correctness. |
| [Windows x64 package probe](https://github.com/kislay-prasad/kim/actions/runs/50522587729/job/155891032233) and [download check](https://github.com/kislay-prasad/kim/actions/runs/50522587729/job/155897320022) | 14,610 extracted files, AMD64 launcher and interpreter, simulated approval and persisted memory, backup and restore across process restart. Linux verified both downloaded checksums. | [PR #126 head](https://github.com/kislay-prasad/kim/commit/12940901619a949533c58e077ca757f00b4b3450) and the earlier #126 merge share tree `ea1af3d3f7b3db1a7261129a4cccb3be316bf725`. This does not establish installer execution, signing, ARM64 operation or physical device acceptance. |

The [#154 ARM64 test build](https://github.com/kislay-prasad/kim/actions/runs/50673577075/job/156362923950) verified the desktop, Ollama and llama-server binary architectures and uploaded an unsigned installer. The ARM64 check ran on a PR build. The historical #126 check above predates the integrated #161 installer. Neither establishes a clean install on the target laptop.

Reproduce the local suites from the pinned checkout with Python and frontend dependencies installed. The register's Python results come from matching the named cases in JUnit, including parameter variants. The audit checked 207 Python test citations and seven frontend file counts against these results. Do not sum per-feature counts because several tests support multiple areas.

```bash
PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1 python -m pytest tests/server tests/security tests/deployment/test_kim* tests/cli/test_serve_local_selection.py -m 'not live and not cloud and not hub' -q --tb=short --junitxml=../audit43.xml
(cd frontend && ./node_modules/.bin/tsc --noEmit && npm test -- --reporter=json --outputFile=../../audit-frontend.json)
```

## Recommended order of work

1. **Verify model isolation on Windows.** After #198 is integrated, run the packaged desktop with dummy keys, proxy settings, an unavailable model and network monitoring. With every switch off, verify each entry point uses only the chosen local model or fails clearly. Turn one service on and confirm only that service is contacted. [Startup](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/cli/serve.py#L268-L365) pins configured or explicit Ollama and [local chat and vision](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/src/ultron/server/voice_ollama.py#L110) reject ambiguous remote metadata. Claude Desktop remains a launchable application.
2. **Prove one control path.** Trace tray, command centre, shortcuts, legacy tools and roles through one orchestrator, permission system and memory. Require approval by default for every consequential action. Test cancellation, stale targets, account changes, revocation and restart across surfaces. Prioritize F03, F15, F38, F39 and F41.
3. **Prove the independent Windows installation and daily voice loop.** Install on a clean Windows 11 account without developer tools. Test offline launch, wake, microphone changes, interruption, speech output, reboot, recovery and uninstall. Exercise F08, F09, F14, F21, F24 and F31 against real files, windows and reminders.
4. **Resolve product decisions before enabling sensitive integrations.** F27 and F28 need participant consent and withdrawal rules. F32 references a section 7b absent from the supplied architecture review, which goes from section 7 to 8. Recover the test-contact criteria before sign-off. F33 needs a licensed, approved model path within the existing provider policy. F40 needs publisher trust governance. Keep F42 and F43 disabled until pairing, revocation and reduced privileges pass review.

## Owner decisions before enabling new access

| Area | Recommended default | Alternative and trade-off |
|---|---|---|
| Edge TTS | Block it and use local Kokoro only. | Allowing it as a fallback sends reply text to an online service and needs explicit approval. |
| OmniRoute | Leave it unselected. It is outside the opt-in decision. | Adding it as a switchable service needs explicit approval. |
| F27 and F28 | Keep capture off. Require reviewed jurisdiction rules, explicit all-party consent per session, immediate withdrawal and deletion controls. Use synthetic fixtures only pending agreement. | A policy for specific jurisdictions requires legal review and clear retention limits. |
| F33 | Keep generation off. Evaluate a licensed local model within the memory budget before any installation. | A separately approved direct Gemini image capability could reduce local GPU demand but sends content off-device. No cloud image path is approved here. |
| F32 | Obtain the original section 7b contact tests. | Approve replacement criteria covering recipient identity, preview changes, cancellation and independently confirmed delivery. |
| F40 | Begin with an owner-maintained trust list and offline catalog. | A managed registry adds publisher review, incident response and hosting obligations. |
| F42 and F43 | Keep networking disabled pending approval of paired devices on a private LAN, with revocation and independent confirmation on the laptop. | An owner-managed private VPN enables off-site access with additional administration and key management. No public listener or deployment. |

## Physical acceptance record required per feature

Follow the [43 individual procedures](windows-acceptance.md) and common installation, offline, microphone and resource checks.

Use the Windows 11 Ryzen 9 8945H laptop with 16 GB RAM and an RTX 4070 Laptop GPU with 8 GB VRAM. Record the feature ID, build SHA and installer hash, OS and driver versions, model, connectivity, preconditions, spoken request where applicable, expected outcome, observed result and redacted evidence. Measure latency and resource use for the timed or GPU-sensitive criteria. Include denial, interruption and stale-approval attempts for consequential actions. Use only approved test accounts and contacts. Record the tester and date, then change the device column independently of the engineering assessment.
