# Past fixes and the property tests that hold them

Source: every row of the lessons logs (380 rows: lessons-archive-2026-10.md + lessons.md, to 5 Dec 2026) and the
failure library F-001..F-041. Row-by-row classification: `/mnt/project-files/meta/property-tests-2026-12-05/inventory-lessons.md`.
78 rows were deterministic logic; they merge into the rules below. The other 302 are judgment or behaviour (see the end).

`python3 tests/mutation_check.py` undoes each n8n fix in a copy of its Code node and confirms a test fails (23/23 caught, 14 Dec; the BbUcL7H2 END_HOUR mutation is occasionally missed by Hypothesis sampling).

## n8n fixes (Code nodes copied by script into tests/fixtures/n8n/, redacted for this public repo: comments dropped, emails, phones and ids replaced; sha256 of the live source kept; live n8n untouched)

| Fix | Workflow (version) | Test |
|---|---|---|
| SR-1 reschedule / can't make it = cancelled, never no-show | B1 outcome marker ekl0X6e0Y67H7bFn (b0e930b4) | test_b1_outcome: never_noshow_with_doubt, reschedule_is_cancelled |
| OUTCOME-1125 fresh 45-180 min, final 6h-72h, final decides clean no-shows | same | CollectAppointments.test_windows, final_clean_noshow |
| JOIN-1202 "i'm here / tried calling" in slot = showed + our miss | same | final_in_slot_join_text_is_our_miss |
| MOVED-1203 move text, rebooking or upcoming booking never auto no-show | same | never_noshow_with_doubt, upcoming_booking_guard |
| MOVED-1203 v5b naive Chicago times (ms included) parse to the real instant | same | ChicagoTimes |
| OVERLAP-1129 another lead's overrun recording ignored | same | other_leads_overrun_does_not_change_decision |
| FAILSAFE Fathom/Callix unreadable never auto no-show | same | never_noshow_with_doubt |
| RESCHED-1213 "can we do 430?" / "not gonna be back home in time" before the call = cancelled (Albert 10 Dec) | same (d6ff0b72) | time_change_text_before_call_is_cancelled |
| Setter STL: no text on reschedules; 8 AM-9 PM ET; 30-min dedupe by contact or phone | Nathan STL BbUcL7H2AYZJ4x4W (486d101b) | test_n8n_fixes.NathanTexts |
| ManyChat keywords kept (short comments); "this offer is garbage" still deleted; hide needs permission; dry run never deletes | Comment auto-delete Z5NleLuQPXqP7jm7 (14cfa6f0) | CommentDeleter |
| Calendly window: smallest of 48..168 h with 8 open slots; base date rules kept | Dynamic window 3a440u77x6M5moZd (1bfb2f4f) | BookingWindow |
| Closers.io review: Monday covers Sat+Sun; each held sales call once | 4sFV0isV8GHMypzI (46946262) | CloserReview |
| DND-BOOKER-1: booking texts reach a booker whose only DND is the old global flag (every channel inactive, no STOP tag); any active SMS/iMessage/All DND (any key case), STOP tag, suppression tag (reactivation-do-not-send, suppress-optout-dnd, dialer-off, bf-gmail-stop, jay-remove-from-blasts), ANY past inbound reply or a do-not-call note blocks; unread history = skip | Pre-call texts v2 GzG0PLDi52ILc2r1 (6a5e8466) | PrecallDndBookers |
| FORMDQ1: a lead whose Typeform answer hit the DQ screen (SaaS, prop firm, agency, affiliate, or "None of these apply to me") gets a red DISQUALIFIED ON THE FORM first line on the #new-calls card; qualifying answers never flagged; card stays <= 2000 chars with role pings (Andy 16 Dec, Philip Wolny) | Booked Call Discord 5UPzP8bovSe1DceO (ef6ed6b3; 04bfdfd0) | test_n8n_fixes.NewCallsDqFlag |
| FORMDQ1b: a form-disqualified lead booked by a setter (Calendly invitee_scheduled_by, setter link, or credited setter call) says "This was manually setter booked." in the flag; the setter call transcript gives "Why booked anyway" under it (or "waiting", re-checked ~35 min after booking: FORMDQ1c) (Andy 16 Dec) | same (04bfdfd0; e1c79fbc) | test_n8n_fixes.NewCallsDqSetter |
| NO-REPLY-NOT-OPTOUT1: a bare "no", "nah", "nope" or "cancel" reply answers a question and never turns on DND; booked leads and clients (calendly-book, booked, customer-dfy, precall-v2...) are opted out only by an explicit STOP-type reply; unbooked "not interested" still opts out (Sunny, 16 Dec: "No" to "do you have the zoom link?") | Reply opt-out CRM-REACT-BLAST-NEG1 v8NF6W3cxRZjKeHN (9462d0df) | test_n8n_fixes.NoReplyNotOptout |
| BOOKED-NO-DND1: while a lead is booked or a client, our reply rule never sets email, call or master DND; an explicit STOP turns off texts only and tags sms-stop + dialer-off, never do-not-contact (Andy 16 Dec: "Make DND impossible while they have a call booked") | Reply opt-out CRM-REACT-BLAST-NEG1 v8NF6W3cxRZjKeHN (9462d0df), HTTP node jsonBody expressions in the fixture | test_n8n_fixes.BookedNoDnd |
| SUPPRESS-SWCLIENT: software-client (any case/padding) is a client tag in the canonical SMS suppression rule, so a client never enters the reactivation texts; plain lead tags still pass (Andy 16 Dec, Jeff Montgomery) | Reactivation F JNnXlDJ8oq3WakYM (a68ce974) + D cLiwJdaPut8ciBqO (372a8190) | test_n8n_fixes.ReactivationClientSuppress |

## Memory rules now in code (.claude/skills/house-rules/scripts/)

| Rule (source) | Code | Test (test_house_rules / test_weekday_hook) |
|---|---|---|
| Weekday next to a date matches the calendar (F-001, F-011) | hooks/weekday_check.py | WeekdayHook |
| Spoken scripts: sentence max 25 words, no client ranking on camera (185, F-049) | copy_rules.script_problems, check_copy.py script | ScriptCopy |
| Team/candidate notes: no "homework", "the catch", "come ready to", "before your next call", "start to finish" (192, F-052) | copy_rules.message_problems, check_copy.py message | MessageVoice |
| Client ad scripts name the winner source ad on line 1 (191, G20a, F-051) | copy_rules.client_script_problems, check_copy.py client-script | ClientScriptSource |
| Lead/client email drafts carry a Sources: line; trading analogies need an "Analogy check:" line (227, F-janready-e3) | copy_rules.email_problems / sourcing_problems, check_copy.py email | test_email_needs_sources_line, test_trading_analogy_needs_check |
| Email sequences: one What-we-teach section per email, no repeats (227) | copy_rules.sequence_problems, check_copy.py sequence | test_sequence_one_section_per_email |
| Contract money terms need a Term source: line (230) | copy_rules.contract_problems, check_copy.py contract | test_contract_money_term_needs_source |
| Wrap-up after a go; no staying open to watch (W1b/W1c, 226, F-061) | hooks/project_rules.py | test_project_rules Dreaming226to231 |
| Confirm before a live write on a statement (AK1, 231) | hooks/project_rules.py | test_project_rules Dreaming226to231 |
| SCALE takes only test-passed ads (SC1, 228) | hooks/project_rules.py | test_project_rules Dreaming226to231 |
| One Discord message per post; long text = note + Doc link (DC1, 229) | hooks/project_rules.py | test_project_rules DC1 |
| Design shown/published only after the taste critic: winner scored first, ours >= winner, 4+ real/legible, sheet, exact bytes (TC1, Andy 14 Dec) | hooks/project_rules.py tc1 + taste-critic/scripts/taste_critic.py | test_project_rules TC1 |
| Thread can't schedule its own later check (P2, 184, F-048) | hooks/project_rules.py | test_project_rules (hooks dir) |
| Scheduled task = fresh session + backup-guard STEP 0 (P3) | hooks/project_rules.py | test_project_rules |
| Resolve only after archive report with Lessons:/Board: lines (P5) | hooks/project_rules.py | test_project_rules |
| Seat runs read their must-read Slite pages before resolving (K4, SW-READ; Slite audit 14 Dec) | hooks/project_rules.py k4 + swarm.must_read | test_project_rules K4K5, test_swarm test_sw_read_* |
| Archive reports carry a "Slite read:" line (K5) | hooks/project_rules.py k5 | test_project_rules K4K5 |
| Slite change has a KB Change Log row before resolve (K1) | hooks/project_rules.py | test_project_rules |
| No text/email to a lead without Andy/Louis in the session (A1) | hooks/project_rules.py | test_project_rules |
| git commit only after tools/check.sh passes (C1, CLAUDE.md) | hooks/project_rules.py | test_project_rules |
| Times to Andy in ET, never UTC/Z (F-002) | times.et_label, copy_rules.report_problems | Reports |
| Rebooking window 7 days, not 30 (F-006) | times.is_rebooking | Windows.test_rebook_7_days |
| 7-day read starts the day after launch | times.review_window | Windows |
| Fathom follow-up stale after 48 h | times.followup_stale | Windows |
| Account CPBC = all bookings / all spend (F-039) | ads_math.account_cpbc | AdMath |
| Scale under $300, break-even $454; kill lines $1,500 / $700 at 0 bookings | ads_math.band, kill | AdMath |
| Rank by bookings then CPBC, never qualified % | ads_math.rank_sets | AdMath |
| 5-set cap counts ACTIVE only | ads_math.active_sets | AdMath |
| Plan total = every lever at its minimum (F-027); reallocate within today's total | ads_math.plan_total_at_minimum, reallocate_ok | AdMath, MoreRules |
| Test budget about 10% and under the daily goal; ceiling binds all scenarios | ads_math.test_budget_ok, within_ceiling | MoreRules |
| Callix per-ad gap over 25% flagged; lead is ad-driven only if fbclid has "adid" | ads_math.callix_gap_flag, ad_driven | MoreRules |
| Raise cap: +30% per set per day, earlier raises that day count (Andy 6 Dec, supersedes +20%) | ads_math.raise_ok | RaiseCap |
| Ads head: $700 with 0 bookings, quality kill (4 held, 0 qualified) = pause (AH-R5-700, AH-R5-QUALITY) | ads_head.decide | test_ads_head.Kills |
| Ads head: tests judged at $1,500 or 5 bookings, extension to $2,100, scale step-down then off on 3rd read (AH-R7-TEST, AH-R5-SCALE) | ads_head.judge_test, decide | test_ads_head.Kills |
| Ads head: card only off Mon/Thu, with a pause breach, none pending; pause only verdict ids; never budgets (AH-MONTHU, AH-ONECARD, AH-R10) | ads_head.decide, gate; hook H1 | test_ads_head.Gates, test_project_rules.H1 |
| Ads head: Callix vs tracker flags (spend/CPBC 10%, cash, unknown 20%, leads), headline stays the tracker (AH-VERIFY-*) | ads_head.decide | test_ads_head.Verify |
| Ads head: lead alarm (2 of 3 days under 5, or last 3 days under half the 3 before) is its own card whatever holds the pause card, a diagnose hand-off, never a Meta change (AH-ALARM-LEADS, hook H1) | ads_head.decide / gate, project_rules.h1 | test_ads_head.Verify.test_leads_alarm_card_whatever_the_hold, test_project_rules.H1.test_lead_alarm_card |
| Sentinel dispatch: never the coordinator; only head event tasks; kill switch (newest row, missing = off); per-head + total + token caps; dedupe by event_key; baselines/test/expired never wake; cash-head falls back to close-head (SW-DISPATCH, SW-KILL, SW-COST) | sentinel.dispatch; hook H5 | test_sentinel.Dispatch, test_project_rules.H5H6 |
| Meta executor: pause/budget/draft only on act_2389616335178001; budget move cap 30%; approval prefix or AH-AUTO-700 verified re-check ($700, 0 tracker AND 0 Callix bookings, unknowns traced, ACTIVE, tracker <26h); kill switch; Validate/Guard/Verify nodes (SW-EXEC) | sentinel.exec_check, auto_recheck; executor 23Jw80ESPSQMr2mn (86cd332f: Guard reads the Data head ads record via node Auto record; pinned exec 652926 refused health 25) | test_sentinel.ExecCheck, ExecutorNodes |
| Sentinel events: kill line from the stamped, fresh, verified Data head record only; "still behind" never wakes; ROAS wakes on a drop only; leads pace 12-5 PM ET; builder_stale to data-head (2h or 2 misses, once per 6h); test runs write test: keys (SW-SENTINEL) | sentinel BeiqAgsXeOCRoDZN Decide (0d8cf366) | test_sentinel.SentinelDecide |
| Head-pushed events (Swarm HQ [X→Y] cards) fire the dispatcher on the next 5-min poll when they have no swarm_dispatch row, never manual, at most every 20 min (dispatcher claims by ET minute) (SW-PENDING, Andy 15 Dec) | sentinel BeiqAgsXeOCRoDZN Undispatched? + Real event? (eefcc895) | test_sentinel.SentinelDecide.test_pending_* |
| Head event runs: shared + own Slite memory read, projection line appended before resolve; only Ads calls the executor and only to pause (SW-EVENTRUN) | hook H6, H1 | test_project_rules.H5H6, H1Exec |
| Heads run as often as needed (Andy 15 Dec 11:14 PM ET): every head run ends with rerun-check; held/blocked work or own open data fixes = rerun next ET hour, behind goal only (or the same blocks again) = in 2 h; 8 AM-10 PM ET, same day only; rerun rows wait until their hour (no dispatch record before); data fixes wake the blocked head; default caps allow a wake every hour (SW-RERUN) | sentinel.rerun_check, rerun_event, dispatch; hook H8 | test_sentinel.Rerun, test_project_rules.H8 |
| Massive action (Andy 14 Dec): run card lists MIN_MOVES "Next moves" (data_first fixes count first), never "nothing to do"/"no move"; proven set gets a +30% step every run while 14d + 3-day CPBC ≤$250, none 23 Dec-1 Jan; DRAFT cards need a #marketing-team draft post with doc + Asana link, no pings/PII (SW-ACT-MIN, SW-ACT-NONE, SW-ACT-SCALE, SW-ACT-DRAFT); status route DbWsLlIWeT1sdSzj kind draft (5fc9276f) | swarm.next_moves, moves_problem, scale_step, draft_post_ok; ads_head AH-SCALE-UP; hook H2, H6 | test_swarm.MassiveAction, test_ads_head.Offense, test_project_rules.H2.test_massive_action_moves_and_drafts |
| Swarm: joint goal CPBC ≤$250 AND show ≥60% → one joint audit card a week; one open HQ card per key (SW-JOINT, SW-CARD) | swarm.joint_ok, joint_card, new_cards | test_swarm.Joint |
| Swarm: cash ROAS 3x north star, cash needed for 3x (SW-ROAS); KPI table per head (SW-KPI) | swarm.roas_status, KPIS | test_swarm.Roas, Stuck.test_every_head_has_main_kpi |
| Swarm: research required after 3 missed runs, a 7-day-old change that didn't work, or no move (SW-STUCK); run card, answers, memory (H2) | swarm.stuck; hook H2 | test_swarm.Stuck, test_project_rules.H2 |
| Show head: 7d show rate (unknown never no-show), set under 50% on 5+ decided → [Show→Ads] card, Andy card only under 60% on 10+ (SH-*) | show_head.decide | test_swarm.ShowHead |
| Show head daily post-mortem of yesterday's calls: every booking with outcome, set, hours ahead, reply after booking, reminders, cause + evidence; splits by set/cause/lead time/reply; team click on a lead-asked cancel = lead cancel; H2 blocks wrap-up without it (SH-PM, Andy 15 Dec) | show_head.pm_problems, pm_summary + hook H2 | test_swarm.PostMortem, test_project_rules.H2 |
| Close head: close rate by payments only ($2K+, never call stage), per closer/tier; cash per booked/held call + implied ROAS at 14%/20%; recording coverage <90% → [Close→Data]; near-miss re-close drafts; lever/rubric coaching drafts; decider → [Close→Show]; red flags → [Close→Ads]; old decisions → morning ask; never sends (CH-*) | close_head.decide, hook H2 CH-SEND, CH-INPUT (showed required, $2K+ cash needs payment_id) | test_close_head, test_project_rules.H2 |
| Ads head offense: scale-up winners (5+ bk, ≤$250, $5K+ show → +20%), rank by cash ROAS / cost per $5K show, test velocity 5/week, 5 bookings no $5K show flagged (AH-SCALE-UP, AH-RANK, AH-TEST-VELOCITY, AH-R7-5K); reconciled cash (SW-CASH) | ads_head.decide, swarm.cash_mtd | test_ads_head.Offense, test_swarm.Cash |
| Ads head standing auto-pause at $700/0 only when verified: sync <26h, Meta ACTIVE today, tracker AND Callix 0 bookings, unknowns traced, url_tags OK, not excepted, attribution flags clear (AH-AUTO-700, hook H1); fatigue swaps allowed inside R10 (AH-FATIGUE); projections on two horizons, move judged on its horizon (SW-PROJECT, hook H2) | ads_head.auto_700_ok, decide; swarm.projection, move_line_ok, stuck | test_ads_head.AutoPause, test_swarm.Projection, test_project_rules.H1/H2 |
| Head review Mon/Wed/Fri (Andy 14 Dec "yes lets do every monday, wednesday, and friday"): each head 0-100 = KPI 35 + moves 30 + reliability 20 + data 15; weakest = lowest with 2+ runs, not-due heads unscored, a recent change gets its horizon unless the KPI got worse; money/ads changes are proposals, code goes by PR, prompt/doctrine applies with a backup; scorecard lint; hook refusals logged (HR-WHEN, HR-GRADE, HR-KPI, HR-MOVES, HR-RELY, HR-DATA, HR-PICK, HR-CHANGE, HR-CARD, HR-LOG; Andy 16 Dec "open the heads and have them read the reviews, and also have them improve based on it": HR-BRIEF, HR-FOLLOW) | head_review.grade, pick, classify, lint, sync, brief, follow_check; hook H7, H9, log_refusal | test_head_review, test_project_rules.H7, H9 |
| Swarm: new head's onboarding audit (SW-ONBOARD, 6 sections, 2+ sources); monthly CEO letter, mood from numbers (SW-LETTER) | swarm.onboarding, mood, lint; hooks H2, H3 | test_swarm.Letter, test_project_rules.H2/H3 |
| Total cash >= cash collected | ads_math.cash_ok | (one-line rule) |
| Show rate: closer miss = showed, reschedule = cancelled, unknown never no-show | ads_math.show_rate | AdMath.test_show_rate |
| Outreach exclusion: suppression tags, dnd, customer tags, Won, buyers by email/phone/name, booked call (F-041, rule 167) | outreach.exclusion_reasons | Exclusion |
| Offer facts: never "you film", "we script", "write/run your ads" (F-040) | copy_rules.ad_problems | OfferFacts |
| Guarantee on images only; no 3M Trading; no "gurus"; no [CHECK] (F-020) | copy_rules.ad_problems | OfferFacts |
| Lead follow-up voice: lowercase, no apology, no payment talk, no "per month", no unnamed "one guy" (rule 166) | copy_rules.lead_followup_problems | LeadVoice |
| "discord" lowercase in email; VSO/BSL→VSL, HVPO→HVCO | copy_rules.email_problems, fix_terms | MoreRules |
| No score codes (0/5/3) to Andy; Fathom /share/ links for outsiders | copy_rules.report_problems | Reports |
| Video house rules (hook, captions, loudness) | claude-editor check_brief / check_render (PR 27) | tests/test_editor.py |
| COPY-REF copy of a reference (ad/page) shown only after a measured compare, picture + sound, mismatches fixed or named (dreaming 200, F-054-F-056) | claude-editor ref_compare.py + check_render gate; house-rules page_compare.py | test_ref_compare |
| DH-STAMP / DH-INPUTS / DH-LIVE: heads decide only on the n8n builder's sha256-stamped record; a changed number, foreign key or stale stamp is refused (Andy 14 Dec "n8n builds the numbers, the bot only judges") | data_head.verify_record, make_inputs, check_inputs, live_problems; hook H4 | test_data_head.Stamp; test_project_rules.H4 |
| DH-ROUTE / DH-SCORE: each data issue is a fix or one owner task, never re-created while open; health = 100 - 15/5/2 | data_head.decide | test_data_head.Route |
| Builder (n8n SZo0v2n9LVC5BxlH): DH-FRESH (bookings 6h, spend/cash 26h, Meta read), DH-CASH, DH-UNLINK, no person names in served records, last 3 records kept | Build inputs, Keep latest, Serve record Code nodes | test_data_head.Builder |
| DH-MONTHCASH / ADFIRST-1214: month cash (ROAS) = DFY deals closed that month + a buyer's first purchase from an ad; backend, installments, upsells out; builder (Callix) and tracker sync count the same (Andy 14 Dec 03:57Z, 04:18Z) | Build inputs (SZo0v2n9LVC5BxlH); Installments split (tracker sync GQvBxNetZZm9cLi0) | test_data_head.Builder.test_month_cash_is_dfy_closed_this_month; test_tracker_cash.AdFirst |
| DH-CASH-DATE (Data head 16 Dec 2026): month-deal DFY cash is dated at the deal's first DFY payment (same Callix prospect or same payer email) for the 7d window, like the tracker's col N; backend 7d = in-window payments that are not month deals | Build inputs (SZo0v2n9LVC5BxlH v1.5.4) | test_data_head.Builder.test_month_cash_7d_dated_at_deal_like_the_tracker |
| DH-THROTTLE: throttled/empty Meta or Callix per-ad reads are missing, never zero | Build inputs | test_data_head.Builder.test_throttled_reads_are_missing_not_zero |
| DH-ADNAME: tracker ad-name rows (col E) resolve to their Meta ad id, so their bookings count per set | Build inputs | test_data_head.Builder.test_ad_name_rows_resolve_to_their_ad |
| DH-BOOK-UNIQ: per-id Callix bookings count unique booked prospects per last ad (not booking events), fallback to events under 90% read; booker_match counts only | Build inputs, Booker ids | test_data_head.Builder.test_book_uniq_counts_unique_bookers_per_last_ad, test_book_uniq_falls_back_to_events, test_booker_ids_skips_cached_today |
| DH-BOOK-AFTER: a Callix booker is not credited to an ad clicked after the booking (ad created after the latest booking, or booking-time campaign differs from the current one); old cache rows re-read | Build inputs, Booker ids | test_data_head.Builder.test_book_after_click_not_credited, test_booker_ids_rereads_old_cache |
| DH-BOOK-LIFE: callix_bookings_30d = unique bookers as of booking over 30d (ads + sets); callix_bookings_life = that count for ads created inside 30d, older ads keep booking events (callix_life_basis) | Build inputs, Windows (d30Ms), Callix booked 14d (since d30Ms) | test_data_head.Builder.test_life_and_30d_are_unique_bookers |
| DH-5K: tracker col Q (Lead Qualified Y/N) filled from Typeform liquid-cash band (Less than $5k = N, $5,000+ = Y), latest answer wins, only blank cells written (n8n agF5Ae4nmoSjuXHQ) | Plan Q writes | test_data_head.ColQFill.test_dh5k_band_maps_to_y_n_and_never_overwrites, test_dh5k_latest_answer_wins_and_nothing_to_write_is_empty, test_dh5k_property_only_blank_cells_written |
| Close head on the truth layer (14 Dec): stamped close record per held call 60d (CR-HELD, CR-MATCH tracker email -> Callix prospect hash -> Jay/Louis call 10+ min within 2 days, each call once; CR-PAY net of refunds, payments deduped by id, each payment once to the latest held call; CR-BOOKED Booked Date >= today-30 like Build inputs; CR-ID sha256 call_id, no email/name/phone out; DH-CLOSE); grades merged by call_id, never over builder fields (only an unknown closer may be named), stale call_ids skipped (CH-TRUTH); CH-COVER unknown = flag; H4 gates close-head and never fails open on non-object JSON; unmatched-payment fixes (audit 14 Dec): CR-PAYPX payers' prospects fetched, CR-SHORTPX prospects of short (under 10 min) sales calls fetched so their held rows match (cash 0, not recorded), CR-PAYCALL payer's own call -> unmatched held row within 1 day (tie = not attached), CR-PRODUCT other products (Paid Ads) never close cash, CR-PRIOR payer paid 21+ days before the call = earlier deal; CR-FATHOM (16 Dec, Close cards 1221523068094329/1221523047442136) a held row with no Callix call is recorded from a Jay/Louis Fathom recording 10+ min (invitee email = row or prospect email within 1 day, else full name in title same day and unique; each recording once, Callix-matched rows use theirs first; read failure = no row changed + DH-CLOSE); CR-FATHOM-NAME (16 Dec, Data head) invitee name = row full name within 1 day (tie skipped), then the row's first name in the title of its only same-day recording, every named row's only fit and distinct first names (joint demo covers both rows), title words never match; CR-BOOKED-ONE ads account.bookings_30d = close booked_30d (booked_def); DH-RAISE sets carry last_raise_date from Meta budget increases (set or its campaign), read failure = last_raise_read false = scale_step holds; data five_k_source col Q coverage | Add close record + Close prospect ids Code nodes; swarm.scale_step; close_head.merge_judgment; data_head CONTEXT close; hook H4 STAMP_HEADS | test_close_record |
| AH-DATA: no auto-pause unless inputs are the stamped record with spend/bookings/Meta verified | ads_head.data_verified | test_ads_head.AutoPause |

## Testable but not covered yet

| Rule | Why not yet |
|---|---|
| Meta Schedule counted from insights conversions + actions | Lives in an n8n read workflow not named in the logs |
| Tracker new vs returning leads (optin-stl-et tag + dateAdded) | Tracker-writer n8n flow not located yet |
| Booking-signal and CAPI fixes (RESCHED-NEVERSENT-1104, KEEPSLOT-CAL-1104, rebooking check) | n8n 33DnQSQi4h1b4oNG is too large for the n8n read tool to return in one call; copy it in a follow-up |
| Clock times in docs equal the real ET time, never in the future | Needs the send hook to know the real time; candidate for the weekday hook |
| Video picks ranked by views/day and engagement/view; Sheets writes with no sparse arrays; CAPI tests never POST; restore scripts plan-only without --apply; media without C2PA stamp | One-off scripts outside this repo; each becomes a test when its script is brought in |

## Not testable (302 rows)

Judgment or behaviour, not logic a program can check on generated inputs. Main groups:
- Checked claims: "live / can't / isn't connected" needs a live read in that turn (F-009, F-010, F-012, F-015, F-024, F-025, F-037).
- Approval and safety: card taps, who can approve, money and messages (F-004, F-013, F-023).
- Reading the ask and building what was said (F-019, F-028, F-031, F-032, F-034).
- Planning stance and forecasts (F-026, F-035), ETAs and wrap-ups (F-007, F-014, F-018).
- Sources of truth and stale memory (F-003, F-005, F-030, F-033, F-036, F-038), contradicting Andy when the check says so (F-021).
- Fit and copy quality calls: whether a lead is a fit, whether a script reads human, tone.
These stay in memory, the flywheel evals and the reviewer pass.
| Truth gate (Andy 14 Dec 03:43Z "if the tracker is missing half the bookings, they should never be making decisions on that"): no card, pause, auto-pause or data-based hand-off while data health <70, freshness unverified, tracker vs Callix 7d bookings/spend gap >10% or missing, any Callix cash above tracker, unknown source >20% or per-set coverage <80%; per-row tracker = Callix exactly (no tolerance; fatigue needs a Callix 30d count); asks on held ids or ads of held sets held; Show joint and Close fit/decider hand-offs held on bad data; held moves → one [Head→Data] card a week + data_first "disgusted" (TG-*, AH-TRUTH, SH-TRUTH, CH-MATCH, CH-PARTIAL); replay of the 13 Dec carded run gives no card | truth_gate; ads_head.truth_filter; show_head, close_head decide; hook H4 (AH-TRUTH, TG-HANDOFF) | test_truth_gate (ReviewFixes), test_close_head.Truth/TruthHandoff, test_project_rules.H4Truth/H1c |
| Callix gap two-sided (CALLIX-GAP); cash reconcile flags lower sources too (SW-CASH); [X→Data] HQ cards reach the Data head (SW-SENTINEL) | ads_math.callix_gap_flag, swarm.cash_mtd, sentinel.hq_event | test_house_rules.MoreRules, test_swarm.Cash, test_sentinel |
| Show rate SR-2 (Andy 14 Dec 03:53Z "cancels count as no shows since we paid for the bookings but didnt take it"): showed / (showed + no-show + cancelled, reschedules included), unknown left out; cancel rate is a Show head KPI (SH-CANCEL, target 15% estimate) | ads_math.show_rate, cancel_rate; show_head.decide | test_house_rules.AdMath, test_swarm.ShowHead |
| Backed-out rate (Andy 14 Dec "the people that texted that they were out, we cancel those guys. We have to track that too and try and minimize that"; a move "is just a reschedule ... counted differently"): each DFY cancel gets one bucket, moved (rescheduled, rebooked within 7d, or Calendly calendar move) never backed out; out by lead text/reason (price, workload, not ready, other direction, unstated), clash not moved counts as backed out; team cleanup (duplicate, dup, after start, disqualified, admin, released no reply) and unknown only in the upper bound; failed GHL reads retried; show record gets counts only (BO-*, BO-PUBLIC, DH-BACKOUT, SH-BACKOUT 4 complete weeks, max 5% estimate) | n8n irU4rRi1CSwNNRJq Classify cancels; builder SZo0v2n9LVC5BxlH Add backed-out; show_head.backout/decide; data_head ROUTES | test_backed_out |
| Creative scorecard frameworks from set-first names (SC-DERIVE, Andy 14 Dec "Apply all." content loop proposal 3): "<SET> \| <CODE> words" reads framework = creative code; set names never frameworks; convention names unchanged | n8n eTLE9He5RPz2Mwak Build scorecard | test_scorecard |
