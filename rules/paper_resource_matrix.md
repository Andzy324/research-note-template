# Paper Resource Matrix Rule

Use this rule when a topic repo maintains a shared resource, method, or experiment matrix.

## Purpose

A matrix page should help readers compare papers without replacing the detailed paper notes. Keep matrix entries short, evidence-grounded, and linked back to note-local figures, tables, or official sources.

## Recommended Matrix Sections

1. **Resource Availability Matrix**
   - project page
   - paper URL
   - code
   - dataset/assets
   - model weights
   - benchmark or evaluation resources
   - simulator/export format when relevant
   - last checked date

2. **Task / Method Snapshot Matrix**
   - task/problem
   - input/output mode
   - compact method summary
   - backbone/component tree
   - representation details
   - local evidence link to pipeline or architecture figure
   - short takeaway

3. **Experiment / Test Protocol Matrix**
   - benchmark/dataset/evaluation suite
   - metric names
   - compared baselines
   - paper-reported results
   - local evidence link to figure/table
   - reproducibility notes only when explicitly requested

## Evidence Policy

- Use official PDF text, source tables, publisher pages, official project pages, or official repositories.
- Existing note prose can guide extraction but cannot override paper truth.
- Do not infer missing public resources from paper-internal experiments.
- Use `Not specified`, `unknown`, or `Not yet released` when evidence is missing.
- Keep links publication-safe for both Obsidian and Quartz.

## Maintenance Policy

Update matrix rows incrementally. Preserve manual edits and existing grouping unless a full regeneration is explicitly requested.

A topic repo can copy `rules/examples/articulated_wm_resource_matrix.example.md` as a concrete example of a domain-specific matrix policy.
