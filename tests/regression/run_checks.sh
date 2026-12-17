#!/bin/bash
# Full physics/visual regression (ported from the TASK-213 tools). Usage:
#   tests/regression/run_checks.sh <preview|full> <outdir>
# preview (~3.5 min): a subset of every check. full (~23 min): 107 shoot scenarios (shard0..3.txt; TASK-388: + level52 (srcId 52 'tiny portal funnel') in shard2 and preview SH1; TASK-386: + level51 (srcId 51 'portal elevator') in shard2 and preview SH1; TASK-384: + level50 (srcId 50 'bridge over the trap') in shard2 and preview SH1; TASK-382: + level49 (srcId 49 'switchback') in shard2 and preview SH1; TASK-380: + level48 (srcId 48 'ski jump') in shard2 and preview SH1; TASK-378: + level47 (srcId 47 'overshoot and come back') in shard2 and preview SH1; TASK-376: + level46 (srcId 46 'backwards through the pair') in shard2 and preview SH1; TASK-374: + level45 (srcId 45 'redirect the geyser') in shard2 and preview SH1; TASK-372: + level44 (srcId 44 'speed from height') in shard2 and preview SH1; TASK-370: + level43 (srcId 43 'decoy portal') in shard2 and preview SH1; TASK-368: + level42 (srcId 42 'the long way round') in shard2 and preview SH1; TASK-366: + level41 (srcId 41 'trampoline pair') in shard2 and preview SH1; TASK-364: + level40 (srcId 40 'ceiling bounce') in shard2 and preview SH1; TASK-362: + level39 (srcId 39 'two-cushion bank') in shard2 and preview SH1; TASK-360: + level38 (srcId 38 'skipping stone') in shard2 and preview SH1; TASK-358: + level37 (srcId 37 'round trip') in shard2 and preview SH1; TASK-356: + level36 (srcId 36 'back of the portal') in shard2 and preview SH1; TASK-354: + level35 (srcId 35 'backboard') in shard2 and preview SH1; TASK-352: + level34 (srcId 34 'chimney') in shard2 and preview SH1; TASK-350: + level33 (srcId 33 'portal off', no teleport required) in shard2 and preview SH1; TASK-347: + touch_aim in shard0 and preview SH0, assemble.py row 'touch_aim' (touch_aim.json); TASK-346: + touch_targets in shard0 and preview SH0, assemble.py row 'touch_targets' (touch_targets.json); TASK-344: + margin_lines in shard0; TASK-339: + viewports in shard0 and preview SH0, assemble.py row 'viewports' (viewports/viewports.json); TASK-338: + portrait_prompt in shard1; TASK-329: level24 (shard3, + preview SH3) was a limit check after srcId 24 lineK 3 -> 2, a win again since TASK-333 (2-line LEVEL24_LINES); TASK-332: level31 (preview SH1, shard2) wins again with a real-player 3-line solution (TASK-328 had made it a limit check, srcId 31 lineK 4 -> 3); TASK-327: + level13 in preview SH1 (srcId 13 lineK 4 -> 2); TASK-313: + telemetry_screens in shard0 and preview SH0, assemble.py row 'telemetry_screens' (screens.json); TASK-311: + telemetry_gaps in shard3 and preview SH3, assemble.py row 'telemetry_gaps' (gaps.json + session_end.json); TASK-310: + editor_drafts in preview SH2, assemble.py row 'editor_drafts' (drafts.json cases a-e); TASK-309: + editor_drafts in shard2; TASK-308: - level7 (srcId 7 removed) from shard2; TASK-306/307: + menu_tab in shard3 and preview SH3; TASK-305: preview SH3 + hud_linesk, guide_l1, SH0 + red_labels; TASK-304: + red_labels in shard0; TASK-303: + guide_l1 in shard3; TASK-302: + hud_linesk in shard3; TASK-300: 80 before srcId 25, 28, 30, 32 were removed, preview SH1 level32 -> level31; TASK-290: + telemetry_hidedrop in shard2; TASK-287: telemetry_bigclose in shard1, under the other shards' CPU load, never alone; TASK-276: + font_fit (also in preview SH0), removed_levels_saved, every tests/visual/shoot.py SCENARIOS key is in one shard, checked by assemble.py row 'shoot coverage'; TASK-248: 79 before srcId 8, 11, 14, 27, 29 were removed; TASK-257: + menu_layout; TASK-258: + map_editor, also in preview SH1 since TASK-259), 24 sim
# scenarios, 12 portal fuzz runs, full invariants/rimtrap/embed, portal_parity (TASK-278; preview --per-kind 10 --math 5000), and in both modes (TASK-280) tests/platform/test_backends.py, test_analytics.py --backend none, the tools/stats_report.py fixture check and (TASK-295) the tools/tap_audit.py self-test tests/stats/tap_audit_check.py (TASK-319: + ga_endcap, tests/platform/ga_endcap.py, session_end length cap; TASK-320: + ga_pending, tests/platform/ga_pending.py, pre-init calls replayed; TASK-325: + ga_unload_cancel, tests/platform/ga_unload_cancel.py, canceled-unload reopen; rows backends, analytics, stats_fixture, tap_audit_selftest). Everything is written under <outdir> (logs/*.log,
# per-check JSON, shoot PNGs); <outdir>/regression.log is assembled at the end (tests/regression/assemble.py) and
# ends with '# SUMMARY', 'failed rows: N [...]' and 'ALL PASS' when N = 0. Exit 0 = ALL PASS, 1 otherwise.
set -u
M=${1:-}; OUT=${2:-}
if [ "$M" != preview ] && [ "$M" != full ] || [ -z "$OUT" ]; then echo "usage: $0 <preview|full> <outdir>" >&2; exit 2; fi
TL=$(cd "$(dirname "$0")" && pwd)
cd "$TL/../.."
D=$(realpath -m "$OUT"); L=$D/logs; mkdir -p "$L"
H="head=$(git rev-parse HEAD) dirty=$(git status --porcelain | grep -v '^?? artifacts' | tr '\n' ' ') ball.js=$(sha256sum js/ball.js | cut -c1-16) portal.js=$(sha256sum js/portal.js | cut -c1-16) levels.js=$(sha256sum js/levels.js | cut -c1-16) date=$(date -Is)"
echo "$H" > "$L/head.txt"
T0=$(date +%s)
if [ "$M" = preview ]; then FC="--cases 40"; SC=S1,W1; RP=--preview; IS="--scenes 50"; PC="--portal-cases 50"; TS="--runs 1 --fills 1"; SEEDS=1; PP="--per-kind 10 --math 5000"
  SH0=level1,level16,map,speed_on,font_fit,red_labels,telemetry_screens,viewports,touch_targets,touch_aim; SH1=level31,level33,level34,level35,level36,level37,level38,level39,level40,level41,level42,level43,level44,level45,level46,level47,level48,level49,level50,level51,level52,level13,telemetry_levels,map_editor; SH2=telemetry_ui,progress_reload,telemetry_editor,menu_layout,editor_drafts; SH3=level24,l19_rim_backside,next_level_order,lines_passed_restore,lines_storage_blocked,telemetry_first60,hud_linesk,guide_l1,menu_tab,telemetry_gaps
else FC=""; SC=S1,S2,S3,S4,S6,S7,S8,S9,S10,S11,S12,S13,S14,W1,W2,W3,W4,W5,W6,W7,W8,W9,W10,W11; RP=""; IS=""; PC=""; TS=""; SEEDS="1 2 3"; PP=""
  SH0=$(cat "$TL/shard0.txt"); SH1=$(cat "$TL/shard1.txt"); SH2=$(cat "$TL/shard2.txt"); SH3=$(cat "$TL/shard3.txt"); fi
# what this run checks, read by assemble.py
printf '{"mode":"%s","shards":["%s","%s","%s","%s"],"sim":"%s","seeds":"%s"}\n' "$M" "$SH0" "$SH1" "$SH2" "$SH3" "$SC" "$SEEDS" > "$L/plan.json"
run() { local n=$1; shift; { echo "$H"; echo "\$ $*"; local t=$(date +%s); "$@"; echo "exit=$? seconds=$(( $(date +%s) - t ))"; } > "$L/$n.log" 2>&1; }
# trail_speed base: git archive 7bf1d25 + fonts/ + img/ + this tree's js/ball.js, js/portal.js, js/levels.js
TB=$D/tsbase; rm -rf "$TB"; mkdir -p "$TB"; git archive 7bf1d25 | tar -x -C "$TB"; cp -r fonts img "$TB/"; cp js/ball.js js/portal.js js/levels.js "$TB/js/"
# group A: shoot shards (browser heavy); --task/--out given as absolute paths so nothing goes to ./artifacts
for i in 0 1 2 3; do eval "S=\$SH$i"; run shoot_s$i python3 -u tests/visual/shoot.py --task "$D/shoot_s$i" --scenarios "$S" & done
# group B: headless node (run_fast.sh = energy/stuck/portal_fast/edge_cases fast physics checks, TASK-272; both modes)
( run edge node tests/physics/edge_cases.mjs --out "$D/edge.json"
  run run_fast tests/physics/run_fast.sh "$D/run_fast"
  for r in 1 2 3; do run rolling_$r node tests/physics/rolling.mjs --out "$D/rolling_$r.json"; done
  run rolling_compare python3 tests/physics/rolling_compare.py --out "$D/rolling.json" "$D/rolling_1.json" "$D/rolling_2.json" "$D/rolling_3.json"
  run inv_fuzz_chains node tests/physics/invariants.mjs --fuzz 1-5 --chains 1-5 $IS --out "$D/invariants_fuzz_chains.json" ) &
wait
# group C: portal fuzz modes (seeds 1-3 full, seed 1 preview)
for m in default crossing backside touching; do for s in $SEEDS; do
  F=""; [ $m != default ] && F="--$m"
  run fuzz_${m}_s$s python3 tests/portal/fuzz.py $F --seed $s $FC --task "$D/fuzz" --out fuzz_${m}_s$s.json & done; done
( run sim python3 tests/portal/sim.py --task "$D/sim" --scenarios $SC --out "$D/sim/sim.json"
  run map_check node tests/visual/map_check.mjs
  run frozen_check node tests/levels/frozen_check.mjs
  run speed_check python3 tests/visual/speed_check.py --out "$D/speed_check.json" ) &
wait
( run preview_check python3 tests/visual/preview_check.py --out "$D/preview_check.json"
  run trail_check python3 tests/visual/trail_check.py --out "$D/trail_check.json"
  run trail_speed python3 tests/visual/trail_speed.py --base "$TB" $TS --out "$D/trail_speed.json" ) &
( run inv_levels node tests/physics/invariants.mjs --levels --out "$D/invariants_levels.json"
  run inv_portal node tests/physics/invariants.mjs --browser --portal-fuzz 1-3 $PC --out "$D/invariants_portal.json" ) &
wait
run rimtrap python3 tests/portal/rimtrap.py --task "$D/rimtrap" --jobs 8 $RP
run embed python3 tests/portal/embed.py --task "$D/embed" --jobs 8 $RP
# TASK-278: node harness vs browser bit-for-bit parity (incl. the glibc sin/cos port), run alone so it is not CPU-starved
run portal_parity node tests/physics/portal_parity.mjs $PP --out "$D/portal_parity.json"
# TASK-280: platform backends, analytics facade (none backend only: no network/relay/credentials), stats fixture;
# TASK-295: tap_audit self-test (temp tap dir, no network, no /var/lib/ga-tap)
run backends python3 tests/platform/test_backends.py --out "$D/backends"
run analytics python3 tests/platform/test_analytics.py --backend none --out "$D/analytics"
run stats_fixture sh -c 'python3 tools/stats_report.py --root tests/stats/fixture --out "$1" && python3 tests/stats/check_fixture.py "$1/report.json"' sh "$D/stats_fixture"
run tap_audit_selftest python3 tests/stats/tap_audit_check.py
# TASK-319: session_end length capped at GA's 86400 s limit (browser, local relay stub, no network)
run ga_endcap python3 tests/platform/ga_endcap.py --out "$D/ga_endcap"
# TASK-320: calls made before the GA init answers are saved at an early unload and replayed once on the next visit
run ga_pending python3 tests/platform/ga_pending.py --out "$D/ga_pending"
# TASK-325: beforeunload with no pagehide after it (canceled navigation): session closed, reopened on input, no doubles
run ga_unload_cancel python3 tests/platform/ga_unload_cancel.py --out "$D/ga_unload_cancel"
rm -rf "$TB"
echo "elapsed_s=$(( $(date +%s) - T0 ))" > "$L/run_checks.done"
python3 "$TL/assemble.py" "$D" "$D/regression.log"
