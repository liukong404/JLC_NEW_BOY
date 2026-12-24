# AgentLens Trace Schema (`agentlens-trace-v1`)

`trace.jsonl` is append-only, one JSON object per line. Every event has `ts` and `type`.
A run directory is one trace (one self-contained unit of work); each executed step is an
observation with a stable, low-cardinality id and index (Langfuse/OTel-style best practice, see
`docs/research/agent-observability-landscape.md`).

## Events

| type | written by | key fields |
|---|---|---|
| `run_start` | runner | `schema`, `project`, `project_name`, `steps[{id,name,cmd}]`, `model`, `skill`, `label`, `agent`, `baseline{present,source,netlist_sha256,lenient,format_validate,netlist_rebuild}` |
| `step_start` | runner | `step_id`, `name`, `index`, `cmd`, `cwd` |
| `snapshot` | runner | `phase` (`before` / `after`), `step_id`, `files{relpath:{sha256,size}}`, `diff{changed,added,removed}` on `after` |
| `process_exit` | runner | `step_id`, `code`, `duration_ms`, `stdout`, `stderr` (run-relative paths), `stdout_sha256`, `stderr_sha256` |
| `verify` | runner | `step_id`, `status` (`PASS/FAIL/INCONCLUSIVE/ERROR`), `results[]`, `lenient`, `duration_ms`, `verify_sha256`, `netlist_sha256`, `netlist_stats` |
| `run_end` | runner | `status`, `exit_code`, `final_verify_status`, `diagnose_status`, `stopped_early`, `duration_ms`, `steps[]`, `artifacts{verify.json,netlist.json,diagnose.json}` |

## Verifier result ids

- `format_validate` → `files[{file,status,errors,warnings,problems[]}]`
- `netlist` → `stats{components,pins,nets,unnamed_nets}`, `duplicates[]`, `probe_elapsed_ms`
- `netlist_baseline` → `diff{equivalent,changed[],missing_pins[],extra_pins[],renamed_nets,counts,base_stats,cand_stats}`

## Integrity model (what `diagnose` verifies by default)

1. Latest `verify.json` sha256 == `verify.verify_sha256` in trace (if recorded).
2. Latest `netlist.json` sha256 == `verify.netlist_sha256` in trace (if recorded).
3. Current project files sha256 == last `snapshot(after).files` when the project path still exists.
4. Any mismatch → `IntegrityError` → CLI exit code `2` with `INTEGRITY_ERROR` (never a silent pass).
   Use `--no-integrity` only for archived runs whose project folder is gone or intentionally changed.

## Run directory layout

```text
runs/<run>/
  trace.jsonl          # append-only events
  stdout.txt|stderr.txt                  # single-step record
  stdout.<step_id>.txt|stderr.<step_id>.txt  # multi-step run
  verify.json          # latest verify report
  netlist.json         # latest canonical netlist (agentlens-netlist-v1)
  diagnose.json        # latest diagnosis (agentlens-diagnose-v1)
```

`agentlens-netlist-v1`: `{format, project, stats, pins{refdes.pin:{net,pin_name,page}}, nets{name:[pins]}, duplicates[]}`.

`agentlens-diagnose-v1`: `{format, status, verify_status, first_bad_step, recovered, recovery_step, steps[], changed_files, changed_source, anti_patterns[], failures[], claims[], suggestions[], evidence}`.
