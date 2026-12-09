# Work Log Archive — 2026-10

Sections moved byte-for-byte from [WORK_LOG.md](../WORK_LOG.md) by `loom-daemon work-docs archive`.

### 2026-10-09

- **PR #118**: sim: attribute the offset Monte Carlo sigma to device groups (#107)
- **PR #115**: sim: bind offset Monte Carlo chunks and resume to one DUT snapshot
- **PR #114**: sim: opt-in Cartesian supply mode for PVT runner (#110)
- **PR #111**: Wire package.json test/check:ci to real simulator-free checks
- **PR #109**: spec: propose offset target via DR-009; reconcile offset row with N=300 MC campaign
- **PR #106**: Preserve exact DUT netlist per PVT campaign and check current-design identity
- **Issue #107** (closed): sim: attribute the 8.6 mV offset Monte Carlo sigma to device groups
- **Issue #113** (closed): sim: bind offset Monte Carlo chunks and resume to one DUT snapshot
- **Issue #101** (closed): Wire package.json test/check:ci to the real simulator-free checks
- **Issue #108** (closed): spec: reconcile the offset row with the N=300 Monte Carlo campaign via a decision record
- **Issue #104** (closed): Preserve the exact DUT netlist for PVT campaigns and check current-design identity
- **PR #103**: tests: add unit tests for gm/ID sweep.py derive_points and interp
- **PR #100**: Make PSRR and noise cross-check disagreements fail validation
- **PR #99**: Validate PVT matrix completeness before accepting spec figures
- **PR #95**: sim: PVT grid record for closed-loop step bench (#86)
- **PR #94**: sim: closed-loop small-step overshoot/settling bench to cross-check AC phase margin (#86)
- **PR #92**: sim: offset Monte Carlo campaign N=300 TT/SS/FF (+SF/FS) on the batch fleet (#85)
- **PR #91**: docs(sim): log third batch noise-grid attempt for #54
- **Issue #102** (closed): tests: add unit tests for gm/ID sweep.py derive_points and interp
- **Issue #96** (closed): Auditor guard review: worktree-write-confinement-unresolved-var should remain blocked
- **Issue #98** (closed): Make PSRR and noise cross-check disagreements fail validation
- **Issue #97** (closed): Validate PVT matrix completeness before accepting spec figures
- **Issue #86** (closed): sim: add a closed-loop small-step (overshoot/settling) bench to cross-check AC phase margin across PVT
- **Issue #85** (closed): sim: run the offset Monte Carlo campaign (TT/SS/FF, batch fleet) on the #52 capability probe
- **PR #87**: test: assert sky130 PDK pin is identical across CI, sim and layout configs
- **PR #89**: spec: check target-spec §2 measured figures against committed PVT records
- **PR #88**: docs(spec): add prior-art survey of public sky130 op-amps
- **PR #84**: Reserve unique simulation record namespaces before writing evidence
- **PR #83**: docs(sim): log second noise-grid re-attempt, fleet runner still klt 0.5.0 (Part of #54)
- **PR #80**: Keep integrator maturity and port metadata consistent with cited sources
- **PR #70**: spec: reconcile ICMR/CMRR rows with record 20261009-103006-566b9a5; DR-008 proposes CMRR target (#66)
- **PR #72**: ci: enforce append-only evidence under sim/ (#67)
- **PR #69**: refactor(sim): consolidate klt sim wrappers and KLT_CMD into spice_harness (#65)
- **PR #64**: sim: seeded-mismatch capability probe for offset Monte Carlo (#52)
- **PR #63**: feat(sim): ICMR and CMRR benches over the PVT grid (issue #53)
- **PR #62**: docs(sim): log noise-grid re-attempt, fleet runner still klt 0.5.0 (Part of #54)
- **PR #61**: test: simulator-free unit tests + CI job (#56)
- **PR #60**: feat(sim): PSRR+/PSRR- and input-referred noise benches as klt sim requests (#54)
- **PR #58**: feat: guard opamp_core.spice against schematic drift in CI; cite for T1 item 1
- **PR #51**: feat: layout flow bring-up and stage-1 input pair (DRC/LVS clean)
- **Issue #81** (closed): tests: assert the sky130 PDK pin is identical across CI, sim and layout configs
- **Issue #82** (closed): spec: mechanically check target-spec §2 measured figures against the committed PVT records
- **Issue #76** (closed): docs: add a prior-art survey — cite and honestly compare against public sky130 op-amp art (CLAUDE.md requirement, currently undelivered)
- **Issue #75** (closed): Reserve unique simulation record namespaces before writing evidence
- **Issue #74** (closed): Keep integrator maturity and port metadata consistent with cited sources
- **Issue #73** (closed): Auditor guard review: gh-api-rawfield-body-literal-at should remain blocked
- **Issue #66** (closed): spec: reconcile the input common-mode range and CMRR rows with the issue #53 PVT records
- **Issue #67** (closed): CI: enforce append-only evidence under sim/ records, corners and netlist snapshots
- **Issue #65** (closed): Consolidate four duplicated klt sim wrappers and KLT_CMD into spice_harness.py
- **Issue #52** (closed): Offset: verify pinned-PDK mismatch and seeded klt sim capability before the Monte Carlo campaign
- **Issue #53** (closed): Add input common-mode range (ICMR) and CMRR benches to the PVT characterization
- **Issue #56** (closed): Add simulator-free CI tests for the Python harness and DR-002 sizing check (T1 items 9/10)
- **Issue #55** (closed): Guard design/netlist/opamp_core.spice against schematic drift in CI and cite it for T1 item 1
### 2026-10-01

- **PR #44**: manifest: cite the PVT characterization report as T1 item 8 evidence
- **PR #42**: design: resize opamp_core per DR-007 to close the GBW/rise-SR gaps
- **Issue #43** (closed): manifest: cite the PVT characterization report as T1 item 8 evidence (the one T1 item achievable without layout)
- **Issue #22** (closed): design: resize opamp_core devices to close the GBW / fall-slew-rate / output-swing gaps issue #20 reconciled
