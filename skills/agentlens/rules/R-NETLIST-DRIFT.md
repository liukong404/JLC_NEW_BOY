# R-NETLIST-DRIFT

- code: `NETLIST_DRIFT`
- trigger: `NETLIST_DRIFT`
- title: 网表漂移：先回滚、再核对、再重验
- added in skill version: 0.2.0
- ledger entry: `ledger.jsonl` seq 1

## Action

发现 NETLIST_DRIFT 时：不要继续叠改；先回滚到 first-bad-step 之前的状态，核对 changed pins 是否有意修改，再带 --baseline-netlist 重新 verify。

## Citation

- kind: skill
- document: skills/agentlens/SKILL.md
- location: Non-negotiable rules #4
- quote_sha256: `02c703537a280b9faefc2d6147ba82a0766a7a4f04477b9014f2709f650b06d8`

> On FAIL: roll back to the first-bad-step, fix, re-verify.

## Provenance

- origin: evolve
- from_case: `tc2-naive`
- evidence_sha256: `03c9111970230e9048f990d394c3253f1c03c7a95526f7f28cb417ff0998436e`
- generator: agentlens-evolve-v1
