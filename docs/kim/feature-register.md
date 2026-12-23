# KIM feature register

[Progress, test runs and priorities](progress-report.md) · [Integrated snapshot](https://github.com/kislay-prasad/kim/commit/4c003a92657e9ecfec673c4d8a05350404e01bf8)

The numbered titles, tiers and acceptance criteria come from the original product register. Each entry assesses the full scope. The final line gives the target to verify on physical hardware. No device pass is recorded here.

The initial evidence links preserve the #161 audit and earlier revisions. Later source references cover integrations #165, #181 and #197. “Integrated through #197” entries name tests rerun on Linux at `4c003a9`. See the [progress report](progress-report.md) for combined test and device limits. PR links give development history. Closed, unmerged PRs are labeled explicitly. Test counts cover only the named examples in the local run. Python names omit the common `test_` prefix. Parameter cases count separately. Spoken-command fixtures usually inject recognized text and bypass the microphone.

<a id="f01"></a>

### F01 · Screen awareness

**Partial** · Core · Ask about anything on screen and get help with the current task.

- **Implemented scope** — A spoken description request previews a local vision capture of the screen or foreground window and rechecks the target. Ambiguous remote metadata blocks capture. Desktop revocation stops new capture and suppresses late results. Window answers are discarded on a detected foreground change.
- **Sources** — [`src/kim/server/private_screen.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/private_screen.py), [`src/kim/server/voice_ollama.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/src/ultron/server/voice_ollama.py), [`src/kim/server/kim_safety.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_safety.py)
- **Related PRs** — [#23](https://github.com/kislay-prasad/kim/pull/23), [#75](https://github.com/kislay-prasad/kim/pull/75), [#105](https://github.com/kislay-prasad/kim/pull/105), [#129](https://github.com/kislay-prasad/kim/pull/129), [#163](https://github.com/kislay-prasad/kim/pull/163)
- **Automated evidence** — Synthetic capture checks scope and cancellation. It does not measure the answer. Malformed model responses stop before image acquisition.
  - [`tests/server/test_private_screen.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/tests/server/test_private_screen.py) · `one_local_capture_after_approval` (3 passed), `describe_window_never_widens_scope` (4 passed), `stop_during_foreground_check_prevents_window_grab` (1 passed)
  - [`tests/server/test_private_screen.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/tests/server/test_private_screen.py) · `unverified_vision_never_captures` (6 passed)
  - [`tests/server/test_private_screen.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/tests/server/test_private_screen.py) · `desktop_revocation_stops_screen_read` (5 passed), `window_result_discarded_if_user_switches_during_inference` (1 passed)
- **Missing functionality** — Grounded task reasoning across applications, selected-element questions and real timing data remain open.
- **Remaining engineering** — Combine UI Automation text with the approved region, isolate untrusted screen instructions and benchmark five applications with warm timings.
- **Integrated follow-up** — [#168](https://github.com/kislay-prasad/kim/pull/168), [#171](https://github.com/kislay-prasad/kim/pull/171) add approved local control text, one selection and same-window questions with a fresh capture per follow-up. A one-minute reference holds the initial question and window identity. See [`focused_control.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/src/ultron/server/focused_control.py), [`window_questions.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/src/ultron/server/window_questions.py), [`test_private_screen.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/tests/server/test_private_screen.py).
- **Integrated through #197** — [#184](https://github.com/kislay-prasad/kim/pull/184) checks foreground identity and unlocked desktop around capture and inference. [#185](https://github.com/kislay-prasad/kim/pull/185) lets the user ask “About my selection, which deadline applies?” after selecting text. KIM requests approval before reading one visible selection of up to 500 characters. Local Ollama answers without screenshots or tools. UI Automation and inference were simulated. Complex controls, cross-application task context and warm timing remain open. See [`private_screen.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/src/ultron/server/private_screen.py) and [`test_private_screen.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/tests/server/test_private_screen.py) · `primary_screen_requires_same_active_desktop` (6 passed), `screen_authority_rechecked_during_model_work` (6 passed), `selection_question_only_after_review` (5 passed), `selection_question_fails_closed_and_recovers` (12 passed).
- **Physical procedure** — [F01](windows-acceptance.md#f01)
- **Windows 11 device · Unverified** — KIM correctly answers what is on screen in five common apps within 10 seconds warm, and no screenshot leaves the PC without permission.

<a id="f02"></a>

### F02 · Live visual guidance (Teach Me Mode)

**Partial** · Advanced · KIM shows step by step how to do something in an app, highlighting where to click.

- **Implemented scope** — KIM can outline one uniquely named visible control after approval.
- **Sources** — [`src/kim/server/voice_highlight.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/voice_highlight.py), [`src/kim/server/private_screen.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/private_screen.py)
- **Related PRs** — [#35](https://github.com/kislay-prasad/kim/pull/35), [#106](https://github.com/kislay-prasad/kim/pull/106)
- **Automated evidence** — Fixture control trees cover ambiguity and target changes. Native DPI restoration skipped here.
  - [`tests/server/test_private_screen.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/tests/server/test_private_screen.py) · `highlight_requires_one_visible_exact_match` (1 passed), `highlight_revalidates_after_walk` (4 passed), `outline_physical_pixels_and_context_cleanup` (4 passed), `native_windows_outline_dpi_restores_caller_without_drawing` (1 skipped)
- **Missing functionality** — There is no multi-step walkthrough that knows when a step succeeded or a window changed.
- **Remaining engineering** — Build a step runner with per-step target checks, back and stop controls, and separate approval for consequential actions. Exercise five Settings and Office flows at mixed scaling.
- **Physical procedure** — [F02](windows-acceptance.md#f02)
- **Windows 11 device · Unverified** — KIM guides a first-time user through five set tasks with correct highlights.

<a id="f03"></a>

### F03 · Natural voice conversations

**Partial** · Core · Wake word, hotkey, speech recognition, natural speech, barge-in and multi-turn context.

- **Implemented scope** — Wake handling, a hotkey, local speech, direct Gemini and Ollama streams, tool-free chat history, cancellation and session-bound approvals exist. Ollama startup stays pinned with ambient keys. Chat rechecks model metadata per request. Local Ollama startup rejects mismatched engine and voice endpoints before contacting either. Spoken help gives two examples for each of eight topics. It respects the active mode and leaves proposed actions unapproved. Tray takeover and verified wake cancel obsolete turns. The command centre retires sessions on input loss and filters playback echoes without joining transcript fragments into a new approval. Pending PC approvals recheck the preview tool and resulting action against current mode permissions. Stop and expiry are checked again before dispatch. The command centre discards the active recording before a spoken notification and resumes with a fresh recorder.
- **In review** — [#198](https://github.com/kislay-prasad/kim/pull/198) lets the owner switch online chat services on one at a time. All are off by default, and an online chat receives no PC tools, saved memory or persona files. Not integrated or device-tested. See the [progress report](progress-report.md#online-model-services).
- **In review (voice actions)** — [#198](https://github.com/kislay-prasad/kim/pull/198) adds offline commands to click a named button, type, press keys, scroll and list what can be clicked. Risky buttons and Enter wait for confirmation. Simulated desktop only. See [`test_voice_actions.py`](../../tests/server/test_voice_actions.py). Not integrated or device-tested.
- **In review (commands that act)** — [#198](https://github.com/kislay-prasad/kim/pull/198) runs typed chat messages through the command engine before the model, sets timers and alarms at once (reminders with a task still ask first), rings them on any open screen even if the PC is idle, opens well-known websites, and shows KIM as the product name. Timer delivery checked in a Linux browser only; the Windows notice while minimised is unverified, and nothing rings while KIM is closed. See [`test_everyday_commands.py`](../../tests/server/test_everyday_commands.py). Not integrated or device-tested.
- **Sources** — [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py), [`src/kim/server/voice_ollama.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/src/ultron/server/voice_ollama.py), [`src/kim/server/voice_gemini.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/voice_gemini.py), [`src/kim/kim_desktop.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/src/ultron/ultron_desktop.py), [`frontend/src/pages/KimPage.tsx`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/frontend/src/pages/UltronPage.tsx), [`frontend/src/lib/voiceShortcut.ts`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/frontend/src/lib/voiceShortcut.ts), [`src/kim/cli/serve.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/cli/serve.py), [`src/kim/engine/ollama.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/src/ultron/engine/ollama.py), [`src/kim/engine/_http_async.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/src/ultron/engine/_http_async.py), [`src/kim/server/voice_help.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/src/ultron/server/voice_help.py), [`frontend/src/lib/voiceExamples.json`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/frontend/src/lib/voiceExamples.json), [`frontend/src/lib/voiceMicrophone.ts`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/frontend/src/lib/voiceMicrophone.ts), [`frontend/src/lib/voiceEcho.ts`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/frontend/src/lib/voiceEcho.ts), [`frontend/src/lib/voiceSession.ts`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/frontend/src/lib/voiceSession.ts), [`frontend/src/lib/voiceCapture.ts`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/frontend/src/lib/voiceCapture.ts)
- **Related PRs** — [#8](https://github.com/kislay-prasad/kim/pull/8), [#12](https://github.com/kislay-prasad/kim/pull/12), [#16](https://github.com/kislay-prasad/kim/pull/16), [#20](https://github.com/kislay-prasad/kim/pull/20), [#21](https://github.com/kislay-prasad/kim/pull/21), [#82](https://github.com/kislay-prasad/kim/pull/82), [#86](https://github.com/kislay-prasad/kim/pull/86), [#99](https://github.com/kislay-prasad/kim/pull/99), [#118](https://github.com/kislay-prasad/kim/pull/118), [#125](https://github.com/kislay-prasad/kim/pull/125), [#128](https://github.com/kislay-prasad/kim/pull/128), [#129](https://github.com/kislay-prasad/kim/pull/129), [#138](https://github.com/kislay-prasad/kim/pull/138), [#141](https://github.com/kislay-prasad/kim/pull/141), [#146](https://github.com/kislay-prasad/kim/pull/146), [#147](https://github.com/kislay-prasad/kim/pull/147), [#148](https://github.com/kislay-prasad/kim/pull/148), [#158](https://github.com/kislay-prasad/kim/pull/158), [#159](https://github.com/kislay-prasad/kim/pull/159), [#161](https://github.com/kislay-prasad/kim/pull/161)
- **Automated evidence** — Synthetic turns test retention, stopping, input loss and provider failure. Frontend tests simulate shortcuts, microphone tracks, playback transcripts and session changes. The real HTTP client queried a synthetic loopback catalog without inference.
  - [`tests/server/test_voice_sessions.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/tests/server/test_voice_sessions.py) · `tray_retains_at_most_ten_pairs_until_reset` (1 passed), `tray_drops_late_data_after_completion_frame` (4 passed)
  - [`tests/server/test_voice_stop.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_stop.py) · `stop_discards_pending_approval_and_profile` (1 passed)
  - [`tests/server/test_voice_providers.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/tests/server/test_voice_providers.py) · `gemini_failure_never_switches_models` (2 passed)
  - [`tests/server/test_tray_mic.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/tests/server/test_tray_mic.py) · `lost_input_pauses_and_cancels_instead_of_using_default` (5 passed)
  - [`tests/cli/test_serve_local_selection.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/tests/cli/test_serve_local_selection.py) · `desktop_engine_stays_pinned_with_cloud_keys` (1 passed), `real_loopback_catalog_with_ambient_proxy` (1 passed), `different_loopback_endpoints_fail_before_any_probe` (8 passed)
  - [`tests/server/test_ollama_voice_stream.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/tests/server/test_ollama_voice_stream.py) · `local_model_rechecked_after_successful_diagnostic` (1 passed)
  - [`frontend/src/lib/voiceShortcut.test.ts`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/frontend/src/lib/voiceShortcut.test.ts) · 2 passed
  - [`frontend/src/components/VoiceGuide.test.tsx`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/frontend/src/components/VoiceGuide.test.tsx) · 2 passed
  - [`tests/server/test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/tests/server/test_offline_voice_commands.py) · `spoken_help_uses_guide_examples_without_execution` (8 passed), `voice_help_respects_session_mode` (1 passed), `spoken_help_cannot_approve_a_pending_change` (1 passed)
  - [`tests/server/test_tray_mic.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/tests/server/test_tray_mic.py) · `hud_takeover_retires_tray_session_once` (1 passed), `verified_wake_interrupts_even_before_first_audio` (2 passed), `delayed_worker_keeps_capture_identity_across_hud_restart` (1 passed)
  - [`tests/server/test_voice_sessions.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/tests/server/test_voice_sessions.py) · `delayed_tray_approval_cannot_enter_new_turn` (2 passed), `current_tray_approval_keeps_original_session` (1 passed)
  - [`frontend/src/lib/voiceMicrophone.test.ts`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/frontend/src/lib/voiceMicrophone.test.ts) · 13 passed
  - [`frontend/src/lib/voiceEcho.test.ts`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/frontend/src/lib/voiceEcho.test.ts) · 22 passed
  - [`frontend/src/lib/voiceSession.test.ts`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/frontend/src/lib/voiceSession.test.ts) · 4 passed
  - [`tests/server/test_voice_modes.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_modes.py) · `approval_requires_both_tool_and_action_in_current_mode` (4 passed)
  - [`tests/server/test_voice_stop.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_stop.py) · `interruption_during_permission_check_blocks_dispatch` (4 passed)
  - [`frontend/src/lib/voiceCapture.test.ts`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/frontend/src/lib/voiceCapture.test.ts) · 8 passed
- **Missing functionality** — A ten-pair buffer does not establish conversation continuity. The tray and window have separate state. Continuity after cancellation, real acoustic echo rejection and the latency budget remain unproven. Interrupted approvals must expire.
- **Remaining engineering** — Unify turn ownership and cancellation, preserve safe context across view changes and verify barge-in during generation, playback and pending actions. Measure first audio on both approved paths.
- **Integrated through #181** — [#172](https://github.com/kislay-prasad/kim/pull/172) restricts packaged voice calls to the launched service. [#175](https://github.com/kislay-prasad/kim/pull/175) isolates editable dictation. [#176](https://github.com/kislay-prasad/kim/pull/176) retires tray sessions on microphone takeover. [#179](https://github.com/kislay-prasad/kim/pull/179) rejects overlong commands and delayed transcripts. [#181](https://github.com/kislay-prasad/kim/pull/181) requires an explicit confirmation for online searches and weather. See [`KimPage.tsx`](https://github.com/kislay-prasad/kim/blob/69105cb024d4e0e9d76fbe1ccaaa66654083c972/frontend/src/pages/UltronPage.tsx), [`voice_lookup.py`](https://github.com/kislay-prasad/kim/blob/69105cb024d4e0e9d76fbe1ccaaa66654083c972/src/ultron/server/voice_lookup.py), [`test_voice_sessions.py`](https://github.com/kislay-prasad/kim/blob/69105cb024d4e0e9d76fbe1ccaaa66654083c972/tests/server/test_voice_sessions.py), [`test_voice_lookup.py`](https://github.com/kislay-prasad/kim/blob/69105cb024d4e0e9d76fbe1ccaaa66654083c972/tests/server/test_voice_lookup.py).
- **Integrated through #197** — [#182](https://github.com/kislay-prasad/kim/pull/182) restores the closed [#180](https://github.com/kislay-prasad/kim/pull/180) chat recording and playback review. The tray and voice window still have separate conversation buffers. See [`chatRecording.ts`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/frontend/src/lib/chatRecording.ts) and [`chatRecording.test.ts`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/frontend/src/lib/chatRecording.test.ts).
- **Integrated follow-up** — [#162](https://github.com/kislay-prasad/kim/pull/162), [#166](https://github.com/kislay-prasad/kim/pull/166), [#170](https://github.com/kislay-prasad/kim/pull/170) bind approvals to preview receipts and reject contaminated follow-ups, interrupted speech and unexpected local services. See [`kim_desktop.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/src/ultron/ultron_desktop.py), [`kim_brain.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/src/ultron/server/ultron_brain.py), [`test_voice_sessions.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/tests/server/test_voice_sessions.py), [`test_tray_mic.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/tests/server/test_tray_mic.py).
- **Integrated through #197** — [#186](https://github.com/kislay-prasad/kim/pull/186) requires the Windows launch credential for every packaged assistant route. [#187](https://github.com/kislay-prasad/kim/pull/187) discards recordings that overlap the speaker tail before accepting approval. [#188](https://github.com/kislay-prasad/kim/pull/188) rejects stale microphone coordination after sleep or a stalled request. Test real acoustic echo, timing and device changes. Separate processes on different ports can still operate independently. See [`test_packaged_voice.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/tests/server/test_packaged_voice.py) · `packaged_policy_cannot_be_selected_by_caller` (8 passed), [`voiceEcho.test.ts`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/frontend/src/lib/voiceEcho.test.ts) and [`voiceMicrophone.test.ts`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/frontend/src/lib/voiceMicrophone.test.ts).
- **Integrated through #197** — [#189](https://github.com/kislay-prasad/kim/pull/189) limits synthesis to one sentence ahead of playback and withholds approval if any audio fails. [#190](https://github.com/kislay-prasad/kim/pull/190) keeps the tray guarded from enqueue through completion and purges interrupted or expired SAPI speech. A native COM call that never returns still needs supervision. No acoustic result has been recorded. See [`orderedSpeech.ts`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/frontend/src/lib/orderedSpeech.ts) and [`test_tray_speech.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/tests/server/test_tray_speech.py) · `expired_output_purges_preview_and_retires_approval` (3 passed), `tray_guard_survives_dequeue_and_releases_after_cancel` (1 passed).
- **Integrated through #197** — [#193](https://github.com/kislay-prasad/kim/pull/193) adds in-memory timings for silence detection and capture, the Whisper request, first response text, sentence buffering and voice preparation in `frontend/src/pages/KimPage.tsx` and `frontend/src/lib/voiceTiming.ts`. The last timestamp is Web Audio scheduling or a system speech start event. Measure actual speaker delay independently.
- **Physical procedure** — [F03](windows-acceptance.md#f03)
- **Windows 11 device · Unverified** — first spoken word within about 1.5 seconds of the end of the request on Gemini, barge-in stops speech and pending actions, and a ten-turn conversation keeps context.

<a id="f04"></a>

### F04 · Human-like avatar

**Partial** · Experimental · A face that lip-syncs, shows expressions and reacts to state.

- **Implemented scope** — An original SVG face reacts to state and samples local playback to choose mouth shapes.
- **Sources** — [`frontend/src/components/KimFace.tsx`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/frontend/src/components/KimFace.tsx), [`frontend/src/lib/avatarPose.ts`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/frontend/src/lib/avatarPose.ts), [`frontend/src/pages/KimPage.tsx`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/frontend/src/pages/UltronPage.tsx)
- **Related PRs** — [#50](https://github.com/kislay-prasad/kim/pull/50), [#51](https://github.com/kislay-prasad/kim/pull/51) (closed, unmerged)
- **Automated evidence** — Synthetic tones exercise four poses, silence and interruption. Appearance changes require approval.
  - [`frontend/src/lib/avatarPose.test.tsx`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/frontend/src/lib/avatarPose.test.tsx) · 4 passed
  - [`tests/server/test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/tests/server/test_offline_voice_commands.py) · `appearance_requires_confirmation_and_rechecks_setting` (1 passed)
- **Missing functionality** — Audio energy and frequency are proxies for mouth movement. Other playback paths lack equivalent timing and there is no measured GPU budget.
- **Remaining engineering** — Drive visemes from synthesis timing, reset on interruption and reduce animation under model load. Compare recorded lip movement with audio.
- **Physical procedure** — [F04](windows-acceptance.md#f04)
- **Windows 11 device · Unverified** — lips match speech within about 100 ms and the avatar never costs more than a few percent of GPU during model work.

<a id="f05"></a>

### F05 · Multiple personalities

**Partial** · High Priority · Secretary, developer, researcher and casual companion modes with different tone and default tools.

- **Implemented scope** — Secretary, developer, researcher and companion switch by voice and restrict tools per session.
- **Sources** — [`src/kim/server/voice_modes.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/voice_modes.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py)
- **Related PRs** — [#13](https://github.com/kislay-prasad/kim/pull/13) (closed, unmerged), [#93](https://github.com/kislay-prasad/kim/pull/93)
- **Automated evidence** — Synthetic commands check mode changes, denied shortcuts and pending approval invalidation.
  - [`tests/server/test_voice_modes.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_modes.py) · `session_style` (4 passed), `restriction_applies_to_model_and_shortcuts` (1 passed), `secretary_still_asks_and_switch_discards_draft` (1 passed)
- **Missing functionality** — Session prompts lack reviewed links to saved preferences. Real tone and suggestion consistency across both model paths are unknown.
- **Remaining engineering** — Bind only approved preferences, enforce the same restrictions at every executor and compare identical requests in each mode.
- **Physical procedure** — [F05](windows-acceptance.md#f05)
- **Windows 11 device · Unverified** — switching by voice changes tone and suggested tools, and no persona can do what the base permissions forbid.

<a id="f06"></a>

### F06 · Universal screen translator

**Partial** · High Priority · Translate text on screen or in an app.

- **Implemented scope** — English or Tamil translation can target the screen, current window or one named half. Ambiguous remote metadata blocks capture. Screen translation rechecks desktop access and the foreground window before returning a window result.
- **Sources** — [`src/kim/server/private_screen.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/private_screen.py), [`src/kim/server/voice_ollama.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/src/ultron/server/voice_ollama.py)
- **Related PRs** — [#23](https://github.com/kislay-prasad/kim/pull/23), [#79](https://github.com/kislay-prasad/kim/pull/79), [#105](https://github.com/kislay-prasad/kim/pull/105), [#129](https://github.com/kislay-prasad/kim/pull/129), [#163](https://github.com/kislay-prasad/kim/pull/163)
- **Automated evidence** — Simulated vision responses check scope and refusal, not language quality. Malformed model responses stop before image acquisition.
  - [`tests/server/test_private_screen.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/tests/server/test_private_screen.py) · `approved_window_translation` (8 passed), `window_capture_fails_closed` (4 passed), `whole_window_requires_explicit_consent` (4 passed)
  - [`tests/server/test_private_screen.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/tests/server/test_private_screen.py) · `unverified_vision_never_captures` (6 passed)
- **Missing functionality** — No arbitrary region picker, accessible text and OCR fallback chain, or layout-preserving translation view.
- **Remaining engineering** — Bind a selection to its window and approval, preserve reading order and verify bilingual text and layout in real applications.
- **Integrated through #197** — [#185](https://github.com/kislay-prasad/kim/pull/185) can translate a single approved text selection into English or Tamil using local Ollama. This leaves arbitrary region selection, OCR, layout preservation and translation quality unverified. See [`focused_control.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/src/ultron/server/focused_control.py).
- **Physical procedure** — [F06](windows-acceptance.md#f06)
- **Windows 11 device · Unverified** — KIM translates a selected window region into English or Tamil with readable layout.

<a id="f07"></a>

### F07 · Clipboard intelligence

**Partial** · Core · Understand and organise what you copy, keep a history and help reuse it.

- **Implemented scope** — [#169](https://github.com/kislay-prasad/kim/pull/169) adds explicit opt-in saves, search, relative lookup and clearing to the existing single-item reader. Up to ten items stay in session memory for ten minutes or until stop. See [`clipboard_history.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/src/ultron/server/clipboard_history.py), [`voice_clipboard.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/src/ultron/server/voice_clipboard.py), [`test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/tests/server/test_offline_voice_commands.py).
- **Sources** — [`src/kim/server/voice_clipboard.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/voice_clipboard.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py)
- **Related PRs** — [#30](https://github.com/kislay-prasad/kim/pull/30) (closed, unmerged), [#91](https://github.com/kislay-prasad/kim/pull/91)
- **Automated evidence** — Synthetic clipboard tests reject replaced and sensitive text.
  - [`tests/server/test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/tests/server/test_offline_voice_commands.py) · `one_clipboard_read_only_after_current_consent` (1 passed), `clipboard_blocks_replaced_or_excluded_data` (2 passed), `disguised_secrets_block_both_clipboard_operations` (12 passed)
- **Missing functionality** — Continuous opt-in history, paste into nonempty editors and broader application support remain open. Secret detection remains heuristic.
- **Remaining engineering** — Test source exclusion before every capture and verify item identity, expiry, target focus and text readback at insertion time.
- **Integrated through #181** — [#174](https://github.com/kislay-prasad/kim/pull/174) adds two-step paste of one safe line into an empty Notepad editor. The native Windows control test checks insertion and truncation. Real Notepad remains unverified. See [`clipboard_paste.py`](https://github.com/kislay-prasad/kim/blob/69105cb024d4e0e9d76fbe1ccaaa66654083c972/src/ultron/server/clipboard_paste.py), [`test_clipboard_paste.py`](https://github.com/kislay-prasad/kim/blob/69105cb024d4e0e9d76fbe1ccaaa66654083c972/tests/server/test_clipboard_paste.py).
- **Integrated through #197** — [#191](https://github.com/kislay-prasad/kim/pull/191) rechecks desktop presence and mode, and checks item age across sleep and wall-clock rollback. [#192](https://github.com/kislay-prasad/kim/pull/192) adds “Start clipboard history in Notepad” followed by “confirm.” Only new copies from that Notepad process qualify while the same editor is focused. The session ends after one minute, five accepted items, a failed check or a stop. Fast copies can escape polling. Wider application support, reliable detection of every change and real Notepad tests remain open. See [`clipboard_session.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/src/ultron/server/clipboard_session.py) and [`test_clipboard_session.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/tests/server/test_clipboard_session.py) · `no_collection_without_current_approval` (6 passed), `cancel_before_next_copy` (9 passed), `no_save_on_late_denial_and_recovery` (5 passed).
- **Physical procedure** — [F07](windows-acceptance.md#f07)
- **Windows 11 device · Unverified** — history is opt-in, secrets are never stored, and "paste what I copied before the address" works.

<a id="f08"></a>

### F08 · File and folder management

**Partial** · Core · Search, organise, rename, move, open and safely manage files.

- **Implemented scope** — Named-root searches return up to ten files. Prefix renaming, batch moves and bounded undo use previews.
- **Sources** — [`src/kim/server/voice_files.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/voice_files.py)
- **Related PRs** — [#26](https://github.com/kislay-prasad/kim/pull/26) (closed, unmerged), [#28](https://github.com/kislay-prasad/kim/pull/28) (closed, unmerged)
- **Automated evidence** — Temporary files cover collisions and undo. Windows rename semantics skipped on Linux.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `batch_preview_move_rename_and_reverse_in_order` (1 passed), `batch_blocks_collisions_outside_and_changes` (1 passed), `undo_refuses_changed_file_and_expiry` (1 passed), `windows_move_only_after_confirmation` (1 skipped)
- **Missing functionality** — General folder operations and recycle-bin recovery are absent from this path. Redirected known folders and more Windows lock scenarios need coverage.
- **Remaining engineering** — Resolve authorized Windows known folders, add reversible folder operations, and verify interruption, collision, system-folder refusal and undo on NTFS.
- **Integrated through #181** — [#177](https://github.com/kislay-prasad/kim/pull/177) checks reviewed folder identity, permission before each write and the resulting file. Individual moves and renames share the batch undo path. Tests include a Windows file sharing lock. See [`voice_files.py`](https://github.com/kislay-prasad/kim/blob/69105cb024d4e0e9d76fbe1ccaaa66654083c972/src/ultron/server/voice_files.py), [`test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/69105cb024d4e0e9d76fbe1ccaaa66654083c972/tests/server/test_voice_files.py).
- **Integrated through #197** — [#194](https://github.com/kislay-prasad/kim/pull/194) adds folder creation in unredirected local Documents and Downloads. Review a separate move into that folder and undo the move within five minutes. See `src/kim/server/voice_folders.py` and `voice_files.py`. Folder removal, safe general redirection, folder rename, recycle recovery and stronger protection against filesystem races remain open. See [`test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/tests/server/test_voice_files.py) · `create_organize_and_undo_with_separate_reviews` (1 passed), `create_folder_rechecks_authority` (8 passed), `user_downloads_known_folder_lookup_without_creating_files` (1 skipped on Linux).
- **In review** — [#198](https://github.com/kislay-prasad/kim/pull/198) adds reviewed folder rename and move between local user folders, with an item count in the preview and undo within five minutes. Recycle-bin recovery and folder removal remain open. Temporary-directory tests with a simulated Windows rename. See [`test_voice_folder_moves.py`](../../tests/server/test_voice_folder_moves.py). Not integrated or device-tested.
- **Physical procedure** — [F08](windows-acceptance.md#f08)
- **Windows 11 device · Unverified** — KIM renames and moves a batch after showing the plan, can undo it, and refuses system folders.

<a id="f09"></a>

### F09 · Workspace management

**Partial** · Core · Open, close, switch, focus and arrange apps and windows.

- **Implemented scope** — Voice can discover and launch apps, focus windows and request a left/right layout. Claude Desktop is an app only.
- **Sources** — [`src/kim/server/windows_apps.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/windows_apps.py), [`src/kim/server/window_layout.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/window_layout.py), [`src/kim/server/pc_control.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/src/ultron/server/pc_control.py)
- **Related PRs** — [#19](https://github.com/kislay-prasad/kim/pull/19) (closed, unmerged), [#43](https://github.com/kislay-prasad/kim/pull/43) (closed, unmerged)
- **Automated evidence** — Mock launches and window identities cover approvals and partial failure. Shell inventory skipped here.
  - [`tests/server/test_windows_app_voice.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/tests/server/test_windows_app_voice.py) · `claude_desktop_requires_confirmation_and_revalidation` (1 passed), `focus_and_arrange_only_after_exact_confirmation` (1 passed), `layout_reports_partial_failure` (1 passed), `windows_shell_inventory_is_readable` (1 skipped)
- **Spoken shortcuts** — Tabs, clipboard, undo, save, zoom, window size, desktop, power, battery, common folders and web searches now act without a model; closing and power still ask first. See `tests/server/test_voice_shortcuts.py`. Real Windows behaviour is unverified, including minimise and maximise.
- **Missing functionality** — Reviewed close and monitor placement are integrated but unproven on real unsaved windows, packaged apps and mixed-DPI displays.
- **Remaining engineering** — Handle unsaved changes and monitor geometry, test Store and desktop aliases, and verify VS Code, Edge, WhatsApp, Spotify and Claude Desktop.
- **Integrated through #197** — [#195](https://github.com/kislay-prasad/kim/pull/195) adds monitor selection with identity, presence and work-area checks in `src/kim/server/display_layout.py` and `window_layout.py`. [#196](https://github.com/kislay-prasad/kim/pull/196) removes process termination from `pc_control.py` and routes a direct, confirmed request through `window_close.py`. KIM leaves save prompts to the user. Application-specific unsaved data protection and real mixed-DPI layouts still need verification. See [`test_windows_app_voice.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/tests/server/test_windows_app_voice.py) · `monitor_approval_rechecked` (6 passed), `refuse_unverified_or_unapproved_close` (11 passed), `close_never_retries_or_answers_a_dialog` (3 passed), `native_monitor_work_areas_are_readable_without_moving_windows` (1 skipped on Linux).
- **Physical procedure** — [F09](windows-acceptance.md#f09)
- **Windows 11 device · Unverified** — "put VS Code on the left and Edge on the right" works, and WhatsApp, Spotify and Claude Desktop are found.

<a id="f10"></a>

### F10 · Digital Workspace Replay

**Partial** · Advanced · Restore a saved working setup: apps, window positions, browser tabs and project files.

- **Implemented scope** — Named two-app layouts can be saved and restored with missing launches previewed.
- **Sources** — [`src/kim/server/saved_workspaces.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/saved_workspaces.py), [`src/kim/server/windows_apps.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/windows_apps.py), [`src/kim/server/window_layout.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/window_layout.py)
- **Related PRs** — [#44](https://github.com/kislay-prasad/kim/pull/44)
- **Automated evidence** — Simulated window state checks stale previews and launch selection.
  - [`tests/server/test_windows_app_voice.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/tests/server/test_windows_app_voice.py) · `local_setup_lifecycle_no_implicit_replay` (1 passed), `restore_only_opens_previewed_missing_app` (1 passed), `replay_declines_if_snapshot_or_running_windows_changed` (1 passed)
- **Missing functionality** — No capture of a working session, browser tabs, project files or free-form window placement.
- **Remaining engineering** — Save a consented manifest excluding private tabs, preview each resource and restore a named setup with safe handling of missing items.
- **Physical procedure** — [F10](windows-acceptance.md#f10)
- **Windows 11 device · Unverified** — "restore my GEPER setup" reopens the saved apps, files and tabs in place.

<a id="f11"></a>

### F11 · Personal workflow recorder

**Partial** · Advanced · Watch a repetitive task, turn it into an editable workflow, test it safely and replay it after approval.

- **Implemented scope** — Explicitly dictated app steps can be edited, dry-run and replayed with step approval.
- **Sources** — [`src/kim/server/voice_workflows.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/voice_workflows.py), [`src/kim/server/windows_apps.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/windows_apps.py), [`src/kim/server/window_layout.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/window_layout.py)
- **Related PRs** — [#45](https://github.com/kislay-prasad/kim/pull/45) (closed, unmerged)
- **Automated evidence** — The five-step test simulates launches and verifies no dry-run execution.
  - [`tests/server/test_windows_app_voice.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/tests/server/test_windows_app_voice.py) · `five_step_workflow_is_editable_and_dry_run_does_nothing` (1 passed), `workflow_rechecks_revision_and_permission` (1 passed)
- **Missing functionality** — There is no user-started observation of real UI actions or general selector-based replay.
- **Remaining engineering** — Add visible opt-in capture with sensitive input exclusion, an editable event timeline, and stop-on-mismatch replay. Verify five real steps.
- **Physical procedure** — [F11](windows-acceptance.md#f11)
- **Windows 11 device · Unverified** — a recorded five-step task can be edited, dry-run and replayed with approval.

<a id="f12"></a>

### F12 · Computer health assistant

**Partial** · Core · Monitor CPU, RAM, GPU, disk, battery and health — diagnose and suggest safe fixes.

- **Implemented scope** — On-demand CPU, RAM, C-drive, battery and NVIDIA samples generate threshold-based advice. A slowdown question samples CPU and memory three times at quarter-second intervals without enumerating applications. KIM reports how often each reached 90% and suggests Task Manager when all three readings are high.
- **Sources** — [`src/kim/server/voice_health.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/src/ultron/server/voice_health.py), [`src/kim/server/pc_control.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/src/ultron/server/pc_control.py), [`src/kim/server/voice_ollama.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/src/ultron/server/voice_ollama.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py)
- **Related PRs** — [#29](https://github.com/kislay-prasad/kim/pull/29), [#81](https://github.com/kislay-prasad/kim/pull/81), [#152](https://github.com/kislay-prasad/kim/pull/152)
- **Automated evidence** — Injected readings cover missing data and GPU cleanup.
  - [`tests/server/test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/tests/server/test_offline_voice_commands.py) · `slow_laptop_reports_evidence_without_logging_processes` (1 passed), `slow_laptop_does_not_guess_at_missing_metrics` (1 passed), `gpu_sampling_releases_driver_on_read_failure` (1 passed)
  - [`tests/server/test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/tests/server/test_offline_voice_commands.py) · `slowdown_compares_repeated_pressure_with_one_spike` (1 passed), `slowdown_low_cpu_and_repeated_memory_pressure` (1 passed), `slowdown_drops_incomplete_readings` (4 passed), `slowdown_respects_voice_mode_before_sampling` (1 passed)
- **Missing functionality** — The slowdown question still uses three short samples. The separate one-minute monitor reports measurements and states that they cannot prove a cause. There is no demonstrated root-cause diagnosis.
- **Remaining engineering** — Use the one-minute readings to answer the slowdown question and correlate them with observed slowdowns. Compare the results against controlled loads and Task Manager on the target device.
- **Integrated through #197** — [#197](https://github.com/kislay-prasad/kim/pull/197) adds “Monitor my laptop health for one minute.” After “confirm” KIM takes 12 samples at five-second intervals. “Read my health report” gives CPU, memory, GPU, video memory, disk, battery and available temperatures. Readings stay in memory and expire two minutes after starting. A lock, mode change or stop discards them. A brief lock between checks can go undetected and many Windows drivers expose no CPU temperature. See [`health_monitor.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/src/ultron/server/health_monitor.py) and [`test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/4c003a92657e9ecfec673c4d8a05350404e01bf8/tests/server/test_offline_voice_commands.py) · `health_monitor_review_and_report` (1 passed), `monitor_discards_inflight_samples` (6 passed), `monitor_denial_and_retry_after_failure` (1 passed), `monitor_does_not_infer_disk_rates_on_counter_reset` (1 passed).
- **Physical procedure** — [F12](windows-acceptance.md#f12)
- **Windows 11 device · Unverified** — "why is my laptop slow" names the real cause from measured data.

<a id="f13"></a>

### F13 · Network diagnostics

**Partial** · High Priority · Find why the internet or Wi-Fi is not working.

- **Implemented scope** — Windows connectivity level, Wi-Fi bars and recent DNS timeout events support read-only advice.
- **Sources** — [`src/kim/server/voice_diagnostics.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/voice_diagnostics.py)
- **Related PRs** — [#39](https://github.com/kislay-prasad/kim/pull/39), [#90](https://github.com/kislay-prasad/kim/pull/90)
- **Automated evidence** — Simulated profiles distinguish connectivity levels. The Windows event filter skipped here.
  - [`tests/server/test_voice_diagnostics.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/tests/server/test_voice_diagnostics.py) · `connection_status_uses_existing_windows_data_only` (5 passed), `dns_access_denied_is_not_a_clean_result` (1 passed), `windows_dns_event_filter` (1 skipped)
- **Missing functionality** — An event is historical evidence. Live DNS, router reachability, latency and throughput remain unknown.
- **Remaining engineering** — Offer separately consented, bounded probes with clear destinations and distinguish access failures from negative results.
- **Physical procedure** — [F13](windows-acceptance.md#f13)
- **Windows 11 device · Unverified** — KIM distinguishes no Wi-Fi, no internet, DNS failure and slow connection correctly.

<a id="f14"></a>

### F14 · Backup manager

**Partial** · Advanced · Create, inspect and restore backups with confirmation.

- **Implemented scope** — Local folder copies have dated manifests, spoken pages, explicit restore approval and a separate destination. The limit is 200 entries and 100 MiB.
- **Sources** — [`src/kim/server/voice_backups.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/voice_backups.py), [`src/kim/server/voice_files.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/voice_files.py), [`deploy/windows/check_offline.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/deploy/windows/check_offline.py)
- **Related PRs** — [#40](https://github.com/kislay-prasad/kim/pull/40), [#123](https://github.com/kislay-prasad/kim/pull/123), [#126](https://github.com/kislay-prasad/kim/pull/126)
- **Automated evidence** — Real temporary files cover leap day, tampering, collision and restore. The packaged probe also tested restart.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `spoken_backup_file_pages_and_version_restore` (1 passed), `spoken_backup_dates_and_pages` (1 passed), `backup_tamper_and_stale_preview` (1 passed), `restore_destination_appearing_after_approval` (1 passed)
- **Missing functionality** — The only destination is an unencrypted copy in Documents on the same device. External targets and a secret-excluding KIM data backup are missing.
- **Remaining engineering** — Add authorized target selection and drive identity checks, exclude sensitive state and test unplug, partial copy, verification and recovery without overwrites.
- **Physical procedure** — [F14](windows-acceptance.md#f14)
- **Windows 11 device · Unverified** — a folder can be backed up, browsed by date and restored after a preview.

<a id="f15"></a>

### F15 · Long-term personal memory

**Partial** · Core · Remember approved preferences, people, projects, decisions and ongoing work.

- **Implemented scope** — Approved facts have a review view, source dates, export, numbered reads, edits and deletion with stale-record checks.
- **Sources** — [`src/kim/server/memory_review.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/memory_review.py), [`src/kim/server/assistant_tools.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/src/ultron/server/assistant_tools.py), [`src/kim/server/kim_safety.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_safety.py), [`frontend/src/components/SavedMemories.tsx`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/frontend/src/components/SavedMemories.tsx)
- **Related PRs** — [#14](https://github.com/kislay-prasad/kim/pull/14), [#107](https://github.com/kislay-prasad/kim/pull/107), [#108](https://github.com/kislay-prasad/kim/pull/108), [#119](https://github.com/kislay-prasad/kim/pull/119), [#120](https://github.com/kislay-prasad/kim/pull/120)
- **Automated evidence** — SQLite and API tests exercise consent, revisions and provenance. The packaged memory probe spans two interpreters.
  - [`tests/server/test_memory_review.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/tests/server/test_memory_review.py) · `preview_edit_remove_and_review` (1 passed), `source_survives_edits_without_retaining_old_text` (1 passed), `spoken_memory_numbers_keep_approvals_and_identity` (1 passed)
- **Missing functionality** — The reviewed fact table does not establish a single inspectable store for inferred items, people, projects and all inherited memory writers. Legacy sources can be unknown.
- **Remaining engineering** — Inventory every writer and retrieval path, reconcile records under the same approval gate, and test review, export, deletion and absence after restart.
- **Physical procedure** — [F15](windows-acceptance.md#f15)
- **Windows 11 device · Unverified** — every remembered fact is visible, editable and deletable, and nothing is saved without consent.

<a id="f16"></a>

### F16 · Universal Search

**Partial** · High Priority · Search files, documents, emails, messages and activity in one place.

- **Implemented scope** — One approved request searches selected local folders for text or Markdown files, decoded email subjects and chat export lines. Results give up to three locations per source. Each folder is limited to 50 entries and each export to 64 KiB. With separate activity permission, the same request can include up to three matching app names ranked by estimated usage over seven days.
- **Sources** — [`src/kim/server/local_search.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/local_search.py), [`src/kim/server/voice_files.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/voice_files.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py), [`docs/kim/local-search.md`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/docs/kim/local-search.md), [`src/kim/server/app_tracker.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/app_tracker.py)
- **Related PRs** — [#26](https://github.com/kislay-prasad/kim/pull/26) (closed, unmerged), [#133](https://github.com/kislay-prasad/kim/pull/133), [#136](https://github.com/kislay-prasad/kim/pull/136)
- **Automated evidence** — Temporary files and MIME fixtures verify a single cross-source query, exclusion, replacement, cancellation and fresh reads. No account was connected.
  - [`tests/server/test_local_search.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/tests/server/test_local_search.py) · `one_approved_query_across_three_sources` (1 passed), `only_selected_sources_and_current_content` (1 passed), `replaced_source_fails_before_read` (1 passed), `stop_during_first_read_discards_results` (1 passed), `exclusions_and_mail_body_never_match` (1 passed)
  - [`tests/server/test_local_search.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/tests/server/test_local_search.py) · `activity_ranked_and_bounded_across_all_four_sources` (1 passed), `activity_permission_rechecked_separately` (1 passed), `midnight_invalidates_activity_confirmation` (1 passed), `unselected_or_cancelled_activity_does_not_read_totals` (1 passed)
- **Missing functionality** — No persistent local index, live mail or messaging connectors, task-level activity search or broad document support. Each request rescans the selected exports.
- **Remaining engineering** — Add revocable source enrollment, local indexing with update and deletion checks, ranking across sources and optional task-level context. Test one query against real authorized sources and an excluded folder.
- **Physical procedure** — [F16](windows-acceptance.md#f16)
- **Windows 11 device · Unverified** — one query finds the right file, email and message among the enabled sources.

<a id="f17"></a>

### F17 · Activity Recall

**Partial** · High Priority · Answer "what was I working on yesterday".

- **Implemented scope** — Opt-in tracking aggregates time for known non-browser apps, supports pause and retains seven days. With tracking off, explicit confirmation can clear all app totals. An approved app-name search works while paused. Changes to tracking settings or the local date invalidate the pending request.
- **Sources** — [`src/kim/server/app_tracker.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/app_tracker.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py), [`src/kim/server/local_search.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/local_search.py)
- **Related PRs** — [#36](https://github.com/kislay-prasad/kim/pull/36) (closed, unmerged), [#104](https://github.com/kislay-prasad/kim/pull/104), [#135](https://github.com/kislay-prasad/kim/pull/135), [#136](https://github.com/kislay-prasad/kim/pull/136)
- **Automated evidence** — Simulated foreground and lock events exercise pruning and exclusion. SQLite tests cover stale approval and permission withdrawal. Logical deletion leaves backups outside its scope.
  - [`tests/server/test_activity_recall.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_activity_recall.py) · `local_ranked_summary_retention_and_no_model_tool` (1 passed), `only_known_non_browser_apps` (1 passed), `lock_during_process_lookup_discards_sample` (1 passed)
  - [`tests/server/test_activity_recall.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_activity_recall.py) · `clear_only_reviewed_app_totals` (1 passed), `history_clear_rejects_changed_rows_even_with_same_count` (1 passed), `activity_permission_rechecked_before_execution` (2 passed)
  - [`tests/server/test_local_search.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/tests/server/test_local_search.py) · `activity_search_requires_consent_and_preserves_pause` (1 passed), `activity_search_excludes_browsers_and_deleted_records` (1 passed), `clearing_history_in_another_session_invalidates_search` (1 passed), `stale_activity_scope_rejects_entire_search_before_read` (1 passed)
- **Missing functionality** — App totals cannot explain which files, tabs or tasks were active yesterday.
- **Remaining engineering** — Add optional, separately scoped context with private-window exclusions and deletion. Compare a day of recall with a consented reference diary.
- **Physical procedure** — [F17](windows-acceptance.md#f17)
- **Windows 11 device · Unverified** — KIM gives a correct summary of yesterday's work from real activity.

<a id="f18"></a>

### F18 · Document comparison

**Partial** · High Priority · Compare documents and point out changes and what matters.

- **Implemented scope** — Authorized local text and simple DOCX comparisons report line, paragraph and rectangular cell changes.
- **Sources** — [`src/kim/server/voice_files.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/voice_files.py), [`src/kim/server/word_comparison.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/word_comparison.py)
- **Related PRs** — [#27](https://github.com/kislay-prasad/kim/pull/27), [#83](https://github.com/kislay-prasad/kim/pull/83), [#103](https://github.com/kislay-prasad/kim/pull/103)
- **Automated evidence** — Document fixtures cover real changes, blank cells and unsupported structures.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `compare_requires_consent_and_excludes_log` (1 passed), `word_comparison_uses_approved_body_only` (1 passed), `contract_table_voice_diff` (1 passed), `reject_ambiguous_or_sensitive_tables` (13 passed)
- **Missing functionality** — No general PDF reader, complex Word structure comparison or grounded explanation of materiality in this command.
- **Remaining engineering** — Extend the supported readers, preserve source anchors and compare a reviewed contract pair including omissions. Keep Gemini access document-specific.
- **Physical procedure** — [F18](windows-acceptance.md#f18)
- **Windows 11 device · Unverified** — KIM lists the real differences between two contract versions without inventing any.

<a id="f19"></a>

### F19 · Project Intelligence Dashboard

**Partial** · High Priority · Track objectives, decisions, milestones, deadlines, blockers and tasks per project.

- **Implemented scope** — The dashboard reads saved project snapshots. Spoken changes to six fields, field clearing and deletion require confirmation. “Read project updates” reads tasks and deadlines two projects at a time, newest project ID first. Follow-ups use the last project number and read current values.
- **Sources** — [`src/kim/server/voice_projects.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/voice_projects.py), [`frontend/src/components/VoiceProjects.tsx`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/frontend/src/components/VoiceProjects.tsx)
- **Related PRs** — [#25](https://github.com/kislay-prasad/kim/pull/25), [#102](https://github.com/kislay-prasad/kim/pull/102), [#122](https://github.com/kislay-prasad/kim/pull/122), [#140](https://github.com/kislay-prasad/kim/pull/140)
- **Automated evidence** — Real SQLite and API tests cover display data and conflicting updates.
  - [`tests/server/test_voice_projects.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/tests/server/test_voice_projects.py) · `project_lifecycle_and_local_view` (1 passed), `clear_project_field_preserves_other_details_and_rechecks_revision` (1 passed), `spoken_project_ids_preserve_review_and_revision_checks` (1 passed)
  - [`tests/server/test_goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_goal_briefing.py) · `brief_pages_project_updates_across_changes` (1 passed), `project_updates_exact_limit_and_empty_page` (1 passed)
- **Missing functionality** — The view depends on manually maintained fields. Activity and approved memory do not reconcile project state or conflicting evidence.
- **Remaining engineering** — Show dated sources, propose changes from authorized context and require review before updating the dashboard. Exercise edits while the view is open.
- **Physical procedure** — [F19](windows-acceptance.md#f19)
- **Windows 11 device · Unverified** — each project shows its current state, and KIM can update it from a conversation after asking.

<a id="f20"></a>

### F20 · Digital Twin

**Partial** · Experimental · A user-controlled model of preferences and working patterns that improves help — never impersonates or acts without permission.

- **Implemented scope** — Approved topic and focus-duration facts affect local task suggestions.
- **Sources** — [`src/kim/server/goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/goal_briefing.py), [`src/kim/server/memory_review.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/memory_review.py)
- **Related PRs** — [#33](https://github.com/kislay-prasad/kim/pull/33), [#117](https://github.com/kislay-prasad/kim/pull/117)
- **Automated evidence** — Synthetic preferences test changes and deletion without creating a hidden profile.
  - [`tests/server/test_goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_goal_briefing.py) · `suggestions_use_visible_approved_preferences_and_respect_edits` (1 passed), `no_automatic_actions_or_persistent_profile` (1 passed), `focus_duration_uses_approved_spoken_memory` (1 passed)
- **Missing functionality** — There is no reviewed working-pattern learner or measurable evidence that suggestions improve.
- **Remaining engineering** — Offer explainable proposals from opted-in data, keep accepted facts in shared memory and measure preference agreement before and after deletion.
- **Physical procedure** — [F20](windows-acceptance.md#f20)
- **Windows 11 device · Unverified** — KIM's suggestions measurably match stated preferences and every learned item is visible.

<a id="f21"></a>

### F21 · Goal Management

**Partial** · High Priority · Track goals, milestones, progress and next actions.

- **Implemented scope** — Goal CRUD, progress, one milestone and next step per goal feed an on-demand local briefing. Users can hear later goals by ID and approve a one-time reminder copy of a next step.
- **Sources** — [`src/kim/server/goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/goal_briefing.py), [`src/kim/server/kim_safety.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_safety.py), [`src/kim/server/reminder_schedule.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/src/ultron/server/reminder_schedule.py), [`src/kim/server/assistant_tools.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/src/ultron/server/assistant_tools.py)
- **Related PRs** — [#15](https://github.com/kislay-prasad/kim/pull/15) (closed, unmerged), [#109](https://github.com/kislay-prasad/kim/pull/109), [#117](https://github.com/kislay-prasad/kim/pull/117), [#130](https://github.com/kislay-prasad/kim/pull/130), [#131](https://github.com/kislay-prasad/kim/pull/131)
- **Automated evidence** — SQLite tests verify approved edits and next-step inclusion. Completed goals drop from the brief. Cross-session tests cover removed goals, stale previews and one delivery.
  - [`tests/server/test_goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_goal_briefing.py) · `brief_tracks_goals_and_reminders` (1 passed), `cancel_and_stale_changes` (1 passed), `spoken_goal_update_never_becomes_a_new_goal` (1 passed)
  - [`tests/server/test_goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_goal_briefing.py) · `brief_continues_by_goal_id_across_changes_and_sessions` (1 passed)
  - [`tests/server/test_recurring_reminders.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_recurring_reminders.py) · `goal_reminder_requires_approval_and_delivers_reviewed_copy_once` (1 passed), `changed_goal_cannot_create_a_reminder` (4 passed)
- **In review** — [#198](https://github.com/kislay-prasad/kim/pull/198) adds a spoken due date per goal. Active goals, the brief and the focus suggestion put overdue and soonest goals first. SQLite tests only. See [`test_goal_urgency.py`](../../tests/server/test_goal_urgency.py). Not integrated or device-tested.
- **Missing functionality** — Active goals appear in ID order without urgency ranking. Approved copies remain separate after edits or deletion. Scheduled delivery of the full briefing is pending.
- **Remaining engineering** — Surface urgent next actions, make related copies easy to review and verify multi-goal delivery across restart.
- **Physical procedure** — [F21](windows-acceptance.md#f21)
- **Windows 11 device · Unverified** — goals appear in the morning brief with next actions.

<a id="f22"></a>

### F22 · Ambient Intelligence

**Partial** · Advanced · Offer useful help at the right moment without being intrusive.

- **Implemented scope** — A separately enabled visual break suggestion observes focus intervals and quiet hours.
- **Sources** — [`src/kim/server/app_tracker.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/app_tracker.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py)
- **Related PRs** — [#49](https://github.com/kislay-prasad/kim/pull/49) (closed, unmerged), [#104](https://github.com/kislay-prasad/kim/pull/104)
- **Automated evidence** — Simulated clocks and activity test budgets, gaps and pause.
  - [`tests/server/test_activity_recall.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_activity_recall.py) · `break_suggestions_have_separate_consent_and_stop_on_pause` (1 passed), `visual_break_budget_and_quiet_hours` (1 passed), `break_observation_resets_on_gaps_or_different_apps` (1 passed)
- **Missing functionality** — There is no general context-aware suggestion loop using authorized screen and notification signals, or user usefulness data.
- **Remaining engineering** — Add dismiss and feedback handling, apply one interruption budget across sources and measure daily frequency and usefulness without taking actions.
- **Physical procedure** — [F22](windows-acceptance.md#f22)
- **Windows 11 device · Unverified** — KIM offers at most a few suggestions a day and the user rates most of them useful.

<a id="f23"></a>

### F23 · Self-learning skill generation

**Partial** · Experimental · Read documentation or an API and propose a reusable skill with tests, declared permissions and approval.

- **Implemented scope** — Integer examples produce an unsigned conversion proposal for separate review and signing.
- **Sources** — [`src/kim/server/conversion_proposal.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/conversion_proposal.py), [`src/kim/server/signed_skills.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/signed_skills.py)
- **Related PRs** — [#59](https://github.com/kislay-prasad/kim/pull/59) (closed, unmerged), [#58](https://github.com/kislay-prasad/kim/pull/58)
- **Automated evidence** — Local examples exercise ambiguity, stale input and trust checks.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `learn_conversion_requires_review_signing_and_install_approval` (1 passed), `learn_rejects_ambiguous_examples` (5 passed), `learn_refuses_changed_source_at_save` (1 passed)
- **Missing functionality** — A linear conversion cannot ingest API documentation, declare arbitrary capabilities or generate and run its own tests.
- **Remaining engineering** — Define a restricted skill format, generate permission manifests and tests from sample docs, run in isolation and require publisher and install approval.
- **Physical procedure** — [F23](windows-acceptance.md#f23)
- **Windows 11 device · Unverified** — KIM produces a working skill for a simple documented API, sandboxed and approved.

<a id="f24"></a>

### F24 · Reminders and Calendar

**Partial** · Core · One-time and repeating reminders, appointments and events.

- **Implemented scope** — Recurring local reminders persist across reopen, with delivery receipts and local appointments. Connected reads have previews. A goal step can become a separately approved reminder. Users can continue after the last spoken reminder number. Delivery waits for recent activity on an unlocked desktop. The tray checks presence again and keeps reminders at least ten minutes late silent. Repeating notices retain the original due time. An approved move preserves the appointment number and duration. KIM checks the original record, time and conflicts again before writing. Notifications stay in the transcript when voice input or a follow-up is active.
- **Sources** — [`src/kim/server/reminder_schedule.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/src/ultron/server/reminder_schedule.py), [`src/kim/server/voice_calendar.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/src/ultron/server/voice_calendar.py), [`src/kim/server/assistant_tools.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/src/ultron/server/assistant_tools.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py), [`src/kim/kim_desktop.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/src/ultron/ultron_desktop.py), [`frontend/src/lib/voiceExamples.json`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/frontend/src/lib/voiceExamples.json), [`frontend/src/lib/voiceCapture.ts`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/frontend/src/lib/voiceCapture.ts)
- **Related PRs** — [#18](https://github.com/kislay-prasad/kim/pull/18), [#37](https://github.com/kislay-prasad/kim/pull/37), [#68](https://github.com/kislay-prasad/kim/pull/68), [#100](https://github.com/kislay-prasad/kim/pull/100), [#110](https://github.com/kislay-prasad/kim/pull/110), [#113](https://github.com/kislay-prasad/kim/pull/113), [#131](https://github.com/kislay-prasad/kim/pull/131), [#132](https://github.com/kislay-prasad/kim/pull/132), [#143](https://github.com/kislay-prasad/kim/pull/143), [#154](https://github.com/kislay-prasad/kim/pull/154), [#161](https://github.com/kislay-prasad/kim/pull/161)
- **Automated evidence** — Temporary databases and simulated clocks cover restart, daylight saving and stale receipts. Fixtures cover ties, cancellation and both permission checks.
  - [`tests/server/test_recurring_reminders.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_recurring_reminders.py) · `weekday_series_survives_reopening_and_catches_up_once` (1 passed), `dst_gap_and_fold` (1 passed), `receipt_retries_order_and_stale_acknowledgement` (1 passed), `connected_calendar_requires_preview_for_read_and_browser` (1 passed)
  - [`tests/server/test_reminder_continuation.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/tests/server/test_reminder_continuation.py) · `reminder_continuation_orders_ties_and_preserves_cancel_review` (1 passed), `cancelled_anchor_requires_fresh_list` (1 passed)
  - [`tests/server/test_recurring_reminders.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_recurring_reminders.py) · `goal_reminder_checks_permissions_again_at_confirmation` (2 passed)
  - [`tests/server/test_recurring_reminders.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_recurring_reminders.py) · `private_reminder_waits_for_active_desktop` (2 passed), `missed_series_preserves_due_time_before_advancing` (1 passed)
  - [`tests/server/test_tray_speech.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/tests/server/test_tray_speech.py) · `tray_reminder_rechecks_presence_and_age` (4 passed)
  - [`tests/server/test_recurring_reminders.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_recurring_reminders.py) · `spoken_reschedule_preserves_identity_duration_and_privacy` (1 passed), `reschedule_rechecks_availability_inside_booking_transaction` (1 passed), `reschedule_rejects_stale_source` (4 passed), `reschedule_rechecks_mode_before_commit` (1 passed), `reschedule_refuses_if_original_has_started` (1 passed), `reschedule_rechecks_local_display_time` (1 passed)
- **Missing functionality** — Sleep, lock transitions and delayed playback still need testing on a physical device. Timely delivery while stopped is unproven. Two-way sync with the chosen calendar is missing.
- **Remaining engineering** — Implement Windows startup and missed-event reconciliation, credential storage and conflict-aware approved calendar writes. Test sleep, reboot and offline edits.
- **Physical procedure** — [F24](windows-acceptance.md#f24)
- **Windows 11 device · Unverified** — repeating reminders fire on time across restarts.

<a id="f25"></a>

### F25 · Notification Intelligence

**Partial** · High Priority · Summarise, sort and prioritise notifications.

- **Implemented scope** — A permission-checked Windows title reader and local reminder ranking answer limited catch-up requests. Users can review either source separately or both together. The reader rechecks mode and desktop activity before disclosing results. Each approved page reads up to five eligible items from a fresh ranking over the last 24 hours. Say “Read Windows notifications page two” or “Read queued reminders page two.”
- **Sources** — [`src/kim/server/voice_notifications.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/src/ultron/server/voice_notifications.py), [`src/kim/server/reminder_schedule.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/src/ultron/server/reminder_schedule.py), [`src/kim/server/assistant_tools.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/src/ultron/server/assistant_tools.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py)
- **Related PRs** — [#32](https://github.com/kislay-prasad/kim/pull/32) (closed, unmerged), [#111](https://github.com/kislay-prasad/kim/pull/111), [#144](https://github.com/kislay-prasad/kim/pull/144), [#151](https://github.com/kislay-prasad/kim/pull/151)
- **Automated evidence** — Fixtures exercise denial, negation and ranking. Windows import skipped here.
  - [`tests/server/test_voice_notifications.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/tests/server/test_voice_notifications.py) · `notification_consent_and_audit` (1 passed), `negated_priority_does_not_outrank_real_alerts` (1 passed), `windows_listener_must_be_allowed_and_only_returns_titles` (1 passed)
  - [`tests/server/test_recurring_reminders.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_recurring_reminders.py) · `voice_summary_ranks_filters_and_limits` (1 passed), `windows_notification_projection_imports` (1 skipped)
  - [`tests/server/test_voice_notifications.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/tests/server/test_voice_notifications.py) · `queued_review_never_reads_windows` (1 passed), `windows_review_never_reads_reminders_even_when_unavailable` (1 passed), `revoked_notification_permission_prevents_both_reads` (1 passed), `lock_during_review_discards_private_content` (4 passed), `combined_review_rechecks_reminder_access_before_read` (1 passed), `invalid_notice_scope_fails_closed` (9 passed)
  - [`tests/server/test_voice_notifications.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/tests/server/test_voice_notifications.py) · `windows_pages_filter_before_slicing_and_require_fresh_consent` (1 passed), `queued_pages_keep_their_source_and_recheck_lock` (1 passed), `combined_page_rebuilds_ranking_after_confirmation` (1 passed), `invalid_page_stays_local_without_reading` (4 passed), `bad_page_argument_prevents_both_reads` (6 passed)
- **Missing functionality** — Changes between page requests can repeat or skip items. Title-only heuristics can miss urgency. First-use OS consent and useful ranking across real applications remain unverified.
- **Remaining engineering** — Test shifting page boundaries and guide the user through Windows permission and revocation. Compare local summaries with labeled private fixtures and verify retention limits.
- **Physical procedure** — [F25](windows-acceptance.md#f25)
- **Windows 11 device · Unverified** — "what did I miss" gives a correct, ranked summary.

<a id="f26"></a>

### F26 · Inbox Intelligence

**Partial** · High Priority · Organise, understand, draft and reply to email.

- **Implemented scope** — An approved Gmail IMAP read classifies subjects into counts. Offline caching stores optional aggregates.
- **Sources** — [`src/kim/server/inbox_summary.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/inbox_summary.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py), [`src/kim/server/assistant_tools.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/src/ultron/server/assistant_tools.py)
- **Related PRs** — [#53](https://github.com/kislay-prasad/kim/pull/53) (closed, unmerged), [#112](https://github.com/kislay-prasad/kim/pull/112), [#116](https://github.com/kislay-prasad/kim/pull/116), [#54](https://github.com/kislay-prasad/kim/pull/54)
- **Automated evidence** — Simulated mail tests cover account binding, certificate rejection and output privacy.
  - [`tests/server/test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/tests/server/test_offline_voice_commands.py) · `gmail_counts_require_consent_and_never_surface_headers` (1 passed), `offline_inbox_is_opt_in_and_count_only` (1 passed), `inbox_approval_binds_account_and_saved_version` (1 passed), `mail_rejects_untrusted_certificate_without_fallback` (2 passed)
- **Missing functionality** — No message-level offline view, folder and label actions, thread summaries or contextual reply flow in this path.
- **Remaining engineering** — Treat mail as untrusted, scope access per account, add thread review and reply previews and verify with an authorized test mailbox.
- **Physical procedure** — [F26](windows-acceptance.md#f26)
- **Windows 11 device · Unverified** — KIM sorts the inbox, drafts replies and sends only after approval.

<a id="f27"></a>

### F27 · Meeting Assistant

**Partial** · Advanced · With consent, transcribe meetings and produce summaries, decisions and follow-ups.

- **Implemented scope** — Marked decisions and actions can be extracted from small local text or Markdown notes, three per page.
- **Sources** — [`src/kim/server/written_notes.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/written_notes.py), [`src/kim/server/voice_files.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/voice_files.py)
- **Related PRs** — [#60](https://github.com/kislay-prasad/kim/pull/60), [#121](https://github.com/kislay-prasad/kim/pull/121)
- **Automated evidence** — Written fixtures test pagination and refusal of live recording.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `written_notes_separate_actions_and_require_approval` (2 passed), `written_note_pages_require_fresh_approval` (6 passed), `recording_requests_stay_off_locally` (5 passed)
- **Missing functionality** — No consented meeting capture, speaker separation, hour-long transcription or automatic extraction from conversation.
- **Remaining engineering** — Define participant notice and consent controls before capture. Validate local speaker attribution, summary fidelity and action recall on authorized recordings.
- **Physical procedure** — [F27](windows-acceptance.md#f27)
- **Windows 11 device · Unverified** — a consented one-hour meeting produces an accurate summary and action list.

<a id="f28"></a>

### F28 · Call Memory

**Blocked** · Advanced · With consent and legal compliance, keep call notes, summaries and follow-ups.

- **Implemented scope** — Written notes and ordinary audio processing exist. Live call recording stays disabled.
- **Sources** — [`src/kim/server/written_notes.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/written_notes.py), [`src/kim/server/audio_studio.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/audio_studio.py)
- **Related PRs** — [#60](https://github.com/kislay-prasad/kim/pull/60), [#121](https://github.com/kislay-prasad/kim/pull/121), [#46](https://github.com/kislay-prasad/kim/pull/46)
- **Automated evidence** — Negative tests exercise refusal and stale files. No consented call ran.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `recording_requests_stay_off_locally` (5 passed), `audio_excludes_meetings_and_stops_on_changed_file` (1 passed), `written_notes_refuse_stale_or_sensitive_sources` (1 passed)
- **Missing functionality** — The owner has not specified a lawful call-consent and retention policy. No call pipeline records consent or handles its withdrawal.
- **Remaining engineering** — Keep disabled pending policy. Require all-party consent evidence, revocation, local retention and deletion controls before integrating F27 and F32.
- **Physical procedure** — [F28](windows-acceptance.md#f28)
- **Windows 11 device · Unverified** — no call is transcribed without recorded consent.

<a id="f29"></a>

### F29 · Appointment Coordinator

**Partial** · Advanced · Help find and agree times with others.

- **Implemented scope** — Local appointments yield up to three proposed times and an unsent draft. KIM intersects the host window with one spoken time range per guest and excludes local conflicts. Times use the computer’s local zone. A separate command can move an existing local appointment after approval. Availability clauses may follow a sentence break.
- **Sources** — [`src/kim/server/voice_calendar.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/src/ultron/server/voice_calendar.py), [`src/kim/server/voice_help.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/src/ultron/server/voice_help.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py)
- **Related PRs** — [#38](https://github.com/kislay-prasad/kim/pull/38) (closed, unmerged), [#113](https://github.com/kislay-prasad/kim/pull/113), [#154](https://github.com/kislay-prasad/kim/pull/154), [#155](https://github.com/kislay-prasad/kim/pull/155), [#156](https://github.com/kislay-prasad/kim/pull/156)
- **Automated evidence** — Fixtures check free intervals and privacy without sending.
  - [`tests/server/test_recurring_reminders.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_recurring_reminders.py) · `proposal_shows_free_intervals_without_sending_or_leaking_details` (1 passed), `spoken_appointments_and_proposal_stay_local` (1 passed)
  - [`tests/server/test_recurring_reminders.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_recurring_reminders.py) · `spoken_guest_windows_intersect_without_sending_or_retaining` (1 passed), `guest_window_respects_host_boundaries_and_exact_fit` (1 passed), `invalid_guest_windows_never_fall_back_to_local_only` (8 passed), `guest_availability_never_widens_to_fit` (3 passed), `guest_proposal_obeys_voice_mode_before_calendar_read` (1 passed), `guest_clock_change_blocks_proposal_before_read` (3 passed), `reschedule_detects_existing_conflict_and_allows_adjacent_slot` (1 passed)
  - [`tests/server/test_recurring_reminders.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_recurring_reminders.py) · `punctuated_spoken_guest_request` (1 passed)
- **Missing functionality** — Spoken windows are unverified. KIM cannot query attendee calendars, convert guest time zones, track responses or book an agreed proposal directly.
- **Remaining engineering** — Support multiple availability ranges and time zones. Recheck shared availability before booking. Bind outgoing approval to exact recipients and times and verify delivery with test accounts.
- **Physical procedure** — [F29](windows-acceptance.md#f29)
- **Windows 11 device · Unverified** — KIM proposes free times and drafts the message for approval.

<a id="f30"></a>

### F30 · Social Media Assistant

**Partial** · Advanced · Draft, organise and schedule posts with approval before publishing.

- **Implemented scope** — Spoken drafts can be queued for review at a scheduled time.
- **Sources** — [`src/kim/server/social_drafts.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/social_drafts.py)
- **Related PRs** — [#52](https://github.com/kislay-prasad/kim/pull/52), [#114](https://github.com/kislay-prasad/kim/pull/114)
- **Automated evidence** — Queue tests cover due-once behavior and refusal of publication.
  - [`tests/server/test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/tests/server/test_offline_voice_commands.py) · `post_queue_due_once_and_no_automatic_publish` (1 passed), `spoken_post_actions_and_review_queue` (1 passed), `spoken_post_numbers_reject_ambiguity_and_publication` (1 passed)
- **Missing functionality** — There is no approved site publishing path or delivery receipt.
- **Remaining engineering** — Choose a supported site, preview the final account and content, require fresh approval, and reconcile uncertain delivery without duplicate posts.
- **Physical procedure** — [F30](windows-acceptance.md#f30)
- **Windows 11 device · Unverified** — a post is drafted, scheduled and published only after approval.

<a id="f31"></a>

### F31 · Morning Briefing

**Partial** · Core · Daily summary of calendar, tasks, reminders, projects and updates.

- **Implemented scope** — A timed generic notice accompanies an on-demand briefing with appointments, goals, projects and reminders. After three active goals or reminders the brief offers spoken continuation when more remain. KIM skips empty projects and reads two with tasks or deadlines before offering continuation. Notices default to off unless explicitly configured. Before noon, the server checks for input within two minutes on the active Windows desktop before releasing a notice. An unclaimed notice can retry after restart.
- **Sources** — [`src/kim/server/goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/goal_briefing.py), [`src/kim/server/voice_calendar.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/src/ultron/server/voice_calendar.py), [`src/kim/server/reminder_schedule.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/src/ultron/server/reminder_schedule.py), [`src/kim/server/voice_projects.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/voice_projects.py), [`src/kim/server/assistant_tools.py`](https://github.com/kislay-prasad/kim/blob/2ac86837d0888ab3bbad60fae2f2467526bb7c6b/src/ultron/server/assistant_tools.py), [`src/kim/server/app_tracker.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/app_tracker.py), [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py)
- **Related PRs** — [#15](https://github.com/kislay-prasad/kim/pull/15) (closed, unmerged), [#25](https://github.com/kislay-prasad/kim/pull/25), [#101](https://github.com/kislay-prasad/kim/pull/101), [#115](https://github.com/kislay-prasad/kim/pull/115), [#117](https://github.com/kislay-prasad/kim/pull/117), [#130](https://github.com/kislay-prasad/kim/pull/130), [#132](https://github.com/kislay-prasad/kim/pull/132), [#140](https://github.com/kislay-prasad/kim/pull/140), [#142](https://github.com/kislay-prasad/kim/pull/142)
- **Automated evidence** — Clock and database tests cover prioritization, scheduling consent and withdrawal. Fixtures check continuation across edits and exact limits.
  - [`tests/server/test_goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_goal_briefing.py) · `morning_notice_is_generic_once_per_day_and_can_be_withdrawn` (1 passed), `brief_prioritizes_current_and_upcoming_local_appointments` (1 passed), `spoken_morning_minutes_need_approval` (6 passed)
  - [`tests/server/test_goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_goal_briefing.py) · `brief_continues_by_goal_id_across_changes_and_sessions` (1 passed)
  - [`tests/server/test_reminder_continuation.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/tests/server/test_reminder_continuation.py) · `brief_offers_next_reminders_only_when_needed` (1 passed)
  - [`tests/server/test_goal_briefing.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_goal_briefing.py) · `brief_pages_project_updates_across_changes` (1 passed), `project_updates_require_project_permission` (1 passed), `no_implicit_morning_notice` (1 passed), `brief_waits_without_blocking_other_events_and_survives_restart` (1 passed), `deferred_brief_expires_or_rechecks_clock` (3 passed), `lock_during_brief_claim_defers_until_next_scheduler_tick` (1 passed)
  - [`tests/server/test_activity_recall.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/tests/server/test_activity_recall.py) · `notice_presence_does_not_inspect_apps` (1 passed)
- **Missing functionality** — Only the generic notice is scheduled. The full brief lacks scheduled playback and authorized inbox updates. Recent input cannot identify the listener or rule out a lock after delivery.
- **Remaining engineering** — Obtain explicit consent for scheduled private speech. Recheck lock state at playback, handle missed delivery, include authorized updates and test sleep through noon.
- **Physical procedure** — [F31](windows-acceptance.md#f31)
- **Windows 11 device · Unverified** — the brief is correct, short and spoken at the chosen time.

<a id="f32"></a>

### F32 · WhatsApp, email and calling assistance

**Partial** · Core · Detailed in review doc section 7b.

- **Implemented scope** — Mail can be drafted and explicitly confirmed after readback. App discovery is separate.
- **Sources** — [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py), [`src/kim/server/windows_apps.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/windows_apps.py)
- **Related PRs** — [#54](https://github.com/kislay-prasad/kim/pull/54), [#112](https://github.com/kislay-prasad/kim/pull/112), [#19](https://github.com/kislay-prasad/kim/pull/19) (closed, unmerged)
- **Automated evidence** — Simulated SMTP checks recipient binding, account changes and ambiguous delivery failures.
  - [`tests/server/test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/tests/server/test_offline_voice_commands.py) · `email_only_explicit_send_after_exact_readback` (1 passed), `email_refuses_unstated_recipients_sensitive_text_and_account_change` (1 passed), `email_delivery_error_does_not_leak_or_retry` (1 passed)
- **Voice messaging** — KIM types a WhatsApp, Teams, Telegram, Slack, Discord or Signal message, reads it back and presses Enter only after an explicit send. Instagram, Messenger and Skype need the chat opened by hand. See `src/kim/server/voice_messages.py` and `tests/server/test_voice_messages.py`. The app shortcuts and message-box names are unverified on real apps; calls are not covered.
- **Missing functionality** — WhatsApp messages and calls lack verified recipient-bound execution. The referenced section 7b test list was absent from the supplied review.
- **Remaining engineering** — Recover the 7b cases, specify supported app interfaces, confirm exact recipients and final content, exclude bodies from logs and use only an authorized test contact.
- **Physical procedure** — [F32](windows-acceptance.md#f32)
- **Windows 11 device · Unverified** — the 7b acceptance tests pass on real apps with a test contact.

<a id="f33"></a>

### F33 · Creative Studio

**Blocked** · Experimental · Creative help including image generation through an approved integration.

- **Implemented scope** — Three procedural wallpaper designs can be saved as new PNG files.
- **Sources** — [`src/kim/server/wallpaper.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/wallpaper.py), [`src/kim/server/voice_files.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/voice_files.py)
- **Related PRs** — [#61](https://github.com/kislay-prasad/kim/pull/61) (closed, unmerged)
- **Automated evidence** — Temporary files verify consent, cancellation and output format.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `wallpaper_saves_new_verified_png_only_after_approval` (3 passed), `wallpaper_stop_prevents_save` (1 passed)
- **Missing functionality** — There is no approved image-generation integration and no model resource or licensing decision.
- **Remaining engineering** — Keep generation disabled until an approved path and license are established. Budget GPU memory, schedule exclusive work and measure peak load.
- **Physical procedure** — [F33](windows-acceptance.md#f33)
- **Windows 11 device · Unverified** — decided integration produces images on request within resource limits.

<a id="f34"></a>

### F34 · Video Editing Assistant

**Partial** · Experimental · Organise clips, cut, add subtitles.

- **Implemented scope** — Local MP4 operations support timed subtitles and short cuts, with a ten-minute input limit and one-minute trim limit.
- **Sources** — [`src/kim/server/video_tools.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/video_tools.py), [`src/kim/server/audio_studio.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/audio_studio.py)
- **Related PRs** — [#47](https://github.com/kislay-prasad/kim/pull/47) (closed, unmerged), [#48](https://github.com/kislay-prasad/kim/pull/48)
- **Automated evidence** — Generated media checks timing and source preservation. Recognition is simulated.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `subtitles_are_local_timed_and_approval_gated` (1 passed), `trim_aligns_audio_video_and_preserves_source` (1 passed)
- **Missing functionality** — Clip organization and timeline editing are missing. Real ten-minute subtitle accuracy is unknown.
- **Remaining engineering** — Add an editable clip sequence, preview edits and compare speech timing, text and cut boundaries with a labeled ten-minute sample.
- **Physical procedure** — [F34](windows-acceptance.md#f34)
- **Windows 11 device · Unverified** — KIM adds accurate subtitles to a 10-minute video and cuts by spoken instruction.

<a id="f35"></a>

### F35 · Audio Studio

**Partial** · Advanced · Transcribe, clean up, voice over and organise audio.

- **Implemented scope** — Local PCM16 WAV cleanup and cached transcription support bounded files.
- **Sources** — [`src/kim/server/audio_studio.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/audio_studio.py)
- **Related PRs** — [#46](https://github.com/kislay-prasad/kim/pull/46)
- **Automated evidence** — Synthetic tones measure filtering. Transcript privacy and cache checks do not measure recognition quality.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `voice_cleanup_reduces_rumble_and_keeps_speech_band` (1 passed), `local_transcript_never_spoken_or_logged` (1 passed), `studio_model_requires_complete_offline_cache` (1 passed)
- **Missing functionality** — No integrated voice-over or library management. Real noisy speech accuracy remains unmeasured.
- **Remaining engineering** — Benchmark paired noisy and clean recordings, add reviewed narration and organize outputs without overwriting originals.
- **Physical procedure** — [F35](windows-acceptance.md#f35)
- **Windows 11 device · Unverified** — a noisy recording is cleaned and transcribed accurately.

<a id="f36"></a>

### F36 · Presentation Builder

**Partial** · High Priority · Create and edit slide decks.

- **Implemented scope** — A structured outline becomes an editable PPTX with up to 30 heading slides and four short lines per slide.
- **Sources** — [`src/kim/server/outline_deck.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/outline_deck.py), [`src/kim/server/voice_files.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/voice_files.py)
- **Related PRs** — [#41](https://github.com/kislay-prasad/kim/pull/41) (closed, unmerged)
- **Automated evidence** — A ten-slide file fixture checks creation, stale input and destination collision. PowerPoint was not run.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `editable_ten_slide_outline_requires_consent` (1 passed), `outline_changed_or_destination_occupied` (1 passed)
- **Missing functionality** — No existing-deck editing, template choice or assisted drafting.
- **Remaining engineering** — Support template-aware edits on a copy, validate layout overflow and open, edit and resave the ten-slide sample in PowerPoint.
- **Physical procedure** — [F36](windows-acceptance.md#f36)
- **Windows 11 device · Unverified** — KIM builds a ten-slide deck from an outline that opens correctly in PowerPoint.

<a id="f37"></a>

### F37 · Expense Assistant

**Partial** · Advanced · Extract and organise expenses from receipts and documents — no banking access.

- **Implemented scope** — Marked totals in INR, USD, GBP and EUR produce local spreadsheet rows with duplicate flags.
- **Sources** — [`src/kim/server/voice_expenses.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/voice_expenses.py)
- **Related PRs** — [#42](https://github.com/kislay-prasad/kim/pull/42)
- **Automated evidence** — Parser fixtures cover uncertainty and currency separation. Windows OCR import skipped here.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `local_expenses_preserve_currency_and_flag_duplicate_rows` (1 passed), `receipt_parser_never_guesses_totals_or_currency` (1 passed), `windows_receipt_ocr_imports` (1 skipped)
- **Missing functionality** — Real receipt layouts, image quality and ambiguous totals lack measured extraction accuracy.
- **Remaining engineering** — Build a labeled receipt folder, review uncertain fields before export and reconcile every currency and duplicate offline. Exclude banking access.
- **Physical procedure** — [F37](windows-acceptance.md#f37)
- **Windows 11 device · Unverified** — a folder of receipts becomes an accurate expense sheet.

<a id="f38"></a>

### F38 · Developer Companion

**Partial** · High Priority · Understand repos, run tests, review changes — approval for commits, pushes, merges and deployments.

- **Implemented scope** — A bounded snapshot of up to ten flat Python files can be submitted to a pinned offline unittest container.
- **Sources** — [`src/kim/server/developer_tests.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/developer_tests.py), [`src/kim/server/voice_files.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/server/voice_files.py)
- **Related PRs** — [#57](https://github.com/kislay-prasad/kim/pull/57) (closed, unmerged)
- **Automated evidence** — Runner fixtures check isolation arguments and output bounds. The real container test skipped without the pinned image.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `unittest_preview_bounds_snapshot_and_never_runs_shell` (1 passed), `unittest_container_constraints_and_output_bound` (1 passed), `unittest_real_container_pass_and_failure` (1 skipped)
- **Missing functionality** — No general repository analysis, failure explanation, proposed patch review or unified approval for inherited Git operations.
- **Remaining engineering** — Exercise the real image, support allowlisted project tests and read-only diffs, and verify separate approvals for every consequential Git or delivery action.
- **Physical procedure** — [F38](windows-acceptance.md#f38)
- **Windows 11 device · Unverified** — KIM runs a repo's tests, explains failures and proposes a fix without committing.

<a id="f39"></a>

### F39 · Multi-Agent Workspace

**Partial** · Advanced · Specialised agents under one permission and orchestration system.

- **Implemented scope** — Two sequential text roles share one approved local source of up to 6,000 characters.
- **Sources** — [`src/kim/server/research_brief.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/research_brief.py), [`src/kim/server/voice_ollama.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/src/ultron/server/voice_ollama.py)
- **Related PRs** — [#56](https://github.com/kislay-prasad/kim/pull/56), [#75](https://github.com/kislay-prasad/kim/pull/75)
- **Automated evidence** — Model doubles exercise citations and revoked consent.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `local_research_and_writer_share_one_approved_source` (1 passed), `research_requires_real_line_numbers` (5 passed), `research_cannot_continue_after_revocation` (2 passed)
- **Missing functionality** — No persistent shared task workspace or complete permission and audit trail across inherited agents.
- **Remaining engineering** — Route roles through one task store and orchestrator, cap privileges to the parent grant and verify revocation and restart with a real local model.
- **Physical procedure** — [F39](windows-acceptance.md#f39)
- **Windows 11 device · Unverified** — a research and writing task split between two roles finishes with one approval trail.

<a id="f40"></a>

### F40 · Skill Marketplace

**Partial** · Future · Find, install, update and remove skills with trust, provenance and permission checks.

- **Implemented scope** — Signed data-only conversions have a local install, update and revocation path.
- **Sources** — [`src/kim/server/signed_skills.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/signed_skills.py)
- **Related PRs** — [#58](https://github.com/kislay-prasad/kim/pull/58)
- **Automated evidence** — Test keys exercise trust and refusal of unexpected packages.
  - [`tests/server/test_voice_files.py`](https://github.com/kislay-prasad/kim/blob/75ef68692729d338c2277937de20ad47d53bfd8a/tests/server/test_voice_files.py) · `signed_conversion_approval_update_and_revocation` (1 passed), `reject_untrusted_or_unexpected_conversion` (8 passed)
- **Missing functionality** — No discoverable catalog, publisher enrollment, review process or distributed revocation mechanism.
- **Remaining engineering** — Define catalog governance, provenance and key rotation. Verify offline operation, removal, unsigned package denial and renewed permission review on updates.
- **Physical procedure** — [F40](windows-acceptance.md#f40)
- **Windows 11 device · Unverified** — a signed skill installs with a permission review and an unsigned one is refused.

<a id="f41"></a>

### F41 · Self-Diagnostics and Recovery

**Partial** · Core · Detect KIM's own failures, explain them and recover safely.

- **Implemented scope** — Startup checks retry metadata requests. Speech reload requires consent and chat errors avoid automatic replay. Configured Ollama failure stops local startup without provider substitution. Local Ollama startup rejects mismatched engine and voice endpoints before contacting either.
- **Sources** — [`src/kim/server/voice_ollama.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/src/ultron/server/voice_ollama.py), [`src/kim/server/voice_diagnostics.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/server/voice_diagnostics.py), [`src/kim/kim_desktop.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/src/ultron/ultron_desktop.py), [`src/kim/cli/serve.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/src/ultron/cli/serve.py)
- **Related PRs** — [#95](https://github.com/kislay-prasad/kim/pull/95), [#98](https://github.com/kislay-prasad/kim/pull/98), [#124](https://github.com/kislay-prasad/kim/pull/124), [#125](https://github.com/kislay-prasad/kim/pull/125), [#128](https://github.com/kislay-prasad/kim/pull/128), [#129](https://github.com/kislay-prasad/kim/pull/129), [#138](https://github.com/kislay-prasad/kim/pull/138)
- **Automated evidence** — Injected service errors and recognition failures test bounded retries. Model and catalog fixtures check unavailability and changed metadata.
  - [`tests/server/test_ollama_voice_stream.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/tests/server/test_ollama_voice_stream.py) · `startup_preserves_context_with_one_chat_request` (1 passed), `chat_503_is_never_replayed` (1 passed)
  - [`tests/server/test_tray_mic.py`](https://github.com/kislay-prasad/kim/blob/2eaa6a6bed4acb8d5a103b926edac4239586d92e/tests/server/test_tray_mic.py) · `recognition_failure_reloads_only_after_new_consent` (4 passed)
  - [`tests/cli/test_serve_local_selection.py`](https://github.com/kislay-prasad/kim/blob/c2236726eeed50d51107ff8325105b0cd01f9b1e/tests/cli/test_serve_local_selection.py) · `configured_ollama_unavailable_does_not_discover_other_engines` (1 passed), `equivalent_local_endpoints_preserve_the_desktop_selection` (1 passed), `explicit_empty_voice_endpoint_never_probes_the_engine` (1 passed)
  - [`tests/server/test_ollama_voice_stream.py`](https://github.com/kislay-prasad/kim/blob/75ff93d3246f745c943ebd49e499dd04f8310b52/tests/server/test_ollama_voice_stream.py) · `local_model_rechecked_after_successful_diagnostic` (1 passed)
- **Missing functionality** — No reliable supervisor or durable safe resume after speech or model process death.
- **Remaining engineering** — Persist minimal task checkpoints, redact diagnostics, explain failures and require renewed approval for uncertain actions. Kill each worker during a real task.
- **Integrated follow-up** — [#170](https://github.com/kislay-prasad/kim/pull/170) checks tray startup and refuses a mismatched local service. See [`kim_desktop.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/src/ultron/ultron_desktop.py), [`test_tray_local_services.py`](https://github.com/kislay-prasad/kim/blob/e68738331c60ff26ae188709682906200a5e6dbf/tests/server/test_tray_local_services.py). Durable recovery remains open.
- **Physical procedure** — [F41](windows-acceptance.md#f41)
- **Windows 11 device · Unverified** — killing the speech or model process is detected, explained and recovered without losing the task.

<a id="f42"></a>

### F42 · Cross-Device Continuity

**Missing** · Future · Carry a task or conversation between the user's own devices.

- **Implemented scope** — A local project handoff preview shows selected fields only.
- **Sources** — [`src/kim/server/voice_projects.py`](https://github.com/kislay-prasad/kim/blob/77372d9702f349bf1f06ac49b40400b983d52fe0/src/ultron/server/voice_projects.py)
- **Related PRs** — [#74](https://github.com/kislay-prasad/kim/pull/74), [#122](https://github.com/kislay-prasad/kim/pull/122)
- **Automated evidence** — Tests verify preview scope and refusal of device operations.
  - [`tests/server/test_voice_projects.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/tests/server/test_voice_projects.py) · `local_handoff_preview_requires_approval_and_excludes_unrelated_fields` (1 passed), `unsupported_device_operations_do_not_reach_a_provider` (6 passed)
- **Missing functionality** — No paired device, encrypted transfer, sync conflict resolution or conversation continuation.
- **Remaining engineering** — Design revocable mutual pairing, end-to-end encrypted synchronization and conflict handling. Test two PCs offline and revoke one.
- **Physical procedure** — [F42](windows-acceptance.md#f42)
- **Windows 11 device · Unverified** — a conversation started on the laptop continues on a second paired PC.

<a id="f43"></a>

### F43 · Remote Companion

**Missing** · Future · Talk to your KIM from elsewhere with strong authentication and permissions.

- **Implemented scope** — Local status and legacy channel guards refuse remote access.
- **Sources** — [`src/kim/server/kim_brain.py`](https://github.com/kislay-prasad/kim/blob/f0faf5df306682cb51a217e3a40921d271141ee0/src/ultron/server/ultron_brain.py), [`src/kim/agents/kim.py`](https://github.com/kislay-prasad/kim/blob/fdc211c7adae8280df4e375af5d8f2b1c978f075/src/ultron/agents/ultron.py)
- **Related PRs** — [#62](https://github.com/kislay-prasad/kim/pull/62)
- **Automated evidence** — Simulated channel claims cannot approve a local action. No phone connected.
  - [`tests/server/test_offline_voice_commands.py`](https://github.com/kislay-prasad/kim/blob/a9914859a5c055a42d5ac7ab42a5e20424a8ebbd/tests/server/test_offline_voice_commands.py) · `legacy_channel_cannot_confirm_local_or_claim_pairing` (1 passed), `remote_status_and_enable_requests_are_local_and_closed` (1 passed)
- **Missing functionality** — No authenticated phone session, reduced remote permissions or second-factor action approval.
- **Remaining engineering** — Keep off by default. Specify pairing and revocation, audit remote requests and require a separate local or second-factor confirmation. Verify with a phone.
- **Physical procedure** — [F43](windows-acceptance.md#f43)
- **Windows 11 device · Unverified** — a paired phone can ask for status and safe actions, and consequential ones need a second confirmation.
