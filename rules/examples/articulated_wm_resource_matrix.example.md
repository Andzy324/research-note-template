# Paper Resource and Experiment Matrix Rule

Use this rule when generating or materially updating paper notes in the Articulated_WM collection.


## Short Prompt Contract

The matrix rule is mandatory for any new or materially updated paper note under `Articulated_WM/`. A user prompt only needs to provide the paper URL and target parent folder; do not require the user to repeat the matrix schema, navigation policy, benchmark-bold policy, or verification policy. Apply this rule incrementally by default.

## Target Collection Note

Update this note whenever a new paper note is created or an existing paper note receives verified resource, task/method, or experiment changes:

- `Articulated_WM/Metadata Guide/Paper Resource and Experiment Matrix.md`

Updates should be incremental. Add or update only the affected paper's resource row, task/method row, and experiment subsection. Preserve existing rows, manual edits, grouping, and publication-safe links unless the user explicitly asks for a full regeneration or reorganization.

## Separation of Concerns

Keep three summaries separate:

1. **Resource Availability Matrix**: one row per paper, for official/public resources.
2. **Task / Method Snapshot Matrix**: one per-paper mini-table, for the paper's problem, mode, pipeline, and compact method backbone.
3. **Experiment / Test Protocol Matrix**: one subsection per paper, for what the paper actually evaluates.

Do not mix paper resources into the method snapshot or experiment table.

At the top of the matrix page, keep a compact `Quick Navigation` section with links to the three matrix sections and a `Paper Navigation Matrix` that links each paper to its note, resource domain group, exact method subsection, and experiment subsection. Use publication-safe relative Markdown links for note jumps and heading-anchor links for in-page jumps. The navigation matrix should have these columns: `Field`, `Paper`, `Note`, `Resource Group`, `Method Group`, `Experiment Section`. Do not put resource/method block ids inside Markdown table rows; Obsidian reading mode may not resolve row-internal block ids. Preserve resource as large domain-grouped tables. Keep method snapshots under the large domain-group anchors, but write each paper as a `#### Paper` subsection followed by a compact two-column `Field | Value` mini-table instead of one 7-column domain table. This preserves table structure while avoiding per-row horizontal dragging. Resource navigation should jump to the relevant domain group anchor, e.g. `<a id="resource-domain-slug"></a>`, `<a id="^resource-domain-slug"></a>`, `^resource-domain-slug` before the domain heading. Method navigation should jump to the exact paper-level method anchor, e.g. `<a id="method-paper-slug"></a>`, `<a id="^method-paper-slug"></a>`, and `^method-paper-slug` immediately before the paper's `####` method heading. Exact paper-level jumps are also required for experiment subsections, where each paper already has its own section. Experiment subsections should keep an explicit `<a id="exp-paper-slug"></a>`, `<a id="^exp-paper-slug"></a>`, and `^exp-paper-slug` immediately before the paper heading.

Keep an `Evidence Caption Convention` note near the top of the page. Evidence links should use the original Figure/Table number plus a short source-caption phrase, for example `[Fig. 2 — method overview](...)` or `[Table 1 — joint metrics](...)`. Prefer links to Obsidian/Quartz-compatible evidence block anchors in the paper note, e.g. `Paper.md#^evidence-source-fig-02-method`, so the user lands on the caption and rendered image/table together.

For figure evidence targets, use this Obsidian-safe image-line format in the target note:

```markdown
<a id="evidence-source-fig-02-method"></a>
<a id="^evidence-source-fig-02-method"></a>
![Figure 2](images/source_fig_02_method.png) ^evidence-source-fig-02-method

> [!figure] Fig. 2. ...
```

Do not put the figure block id on a standalone line before the image; Obsidian may report `Not found` for links such as `Paper.md#^evidence-source-fig-02-method`. Do not put the Markdown image inside the figure callout as `> ![...]`, and do not place the caption callout before the image. The uniform figure evidence order is always HTML anchors, plain Markdown image line with the block id, blank line, then the `> [!figure]` caption callout. For table evidence, use the same image-line format when the table is represented by a rendered image. If the evidence is a Markdown table or a callout without a single image embed line, place both HTML anchors immediately before the evidence block and keep a standalone `^evidence-...` block id immediately before that block. Do not paste full captions into matrix cells. Full source captions belong in the individual paper note next to the local figure/table asset. Use direct image/table asset links only as a clearly labeled fallback, e.g. `direct asset fallback`, when the evidence is not embedded in the paper note.

## Resource Availability Matrix Format

Group rows by primary domain / paper collection. Use one row per paper.

| Paper | Paper URL | Year / Status | Project Page | Code Repo | Code Status | Dataset / Assets | Dataset Status | Model Weights | Public Benchmark Availability | Simulator / Format | Last Checked |
|---|---|---|---|---|---|---|---|---|---|---|---|

### Resource Field Rules

- **Paper:** publication-safe relative Markdown link to the paper note.
- **Paper URL:** official paper/arXiv/publisher URL.
- **Year / Status:** year plus accepted venue / arXiv preprint / under review when verified.
- **Project Page:** official page only; otherwise `Not specified`.
- **Code Repo:** official repository only; otherwise `Not specified`.
- **Code Status:** use `released`, `partial release`, `promised`, `not specified`, or `not applicable`.
- **Dataset / Assets:** official dataset, generated assets, benchmark assets, or `Not specified`.
- **Dataset Status:** use `downloadable`, `partial release`, `promised`, `not specified`, or `not applicable`.
- **Model Weights:** official model/checkpoint link or `Not specified`.
- **Public Benchmark Availability:** distinguish `public benchmark`, `paper-internal evaluation`, `promised`, or `not specified`.
- **Simulator / Format:** list supported simulator or formats only when stated by the paper, project page, or official repository.
- **Last Checked:** exact date in `YYYY-MM-DD`.

## Task / Method Snapshot Matrix Format

Group entries by primary domain / paper collection. Use one per-paper section with a two-column mini-table:

```markdown
#### [Paper](<../Domain/Paper/Paper.md>)

| Field | Value |
|---|---|
| Task / Problem | ... |
| Mode | ... |
| Method Summary | ... |
| Pipeline Evidence | ... |
| Backbone / Component Tree | ... |
| Component / Representation Details | ... |
| Short Takeaway | ... |
```

Do not use a 7-column method table for this section; it is too wide for the hub and forces horizontal dragging.

### Task / Method Field Rules

- **Paper:** publication-safe relative Markdown link to the paper note.
- **Task / Problem:** one or two sentences describing what the paper is trying to solve, e.g. `physics-aware image-to-video generation`, `static scene to articulated URDF conversion`, or `single-image explorable 3D world generation`.
- **Mode:** compact method-interface statement. Put input/output here, not as separate scattered fields. Recommended pattern: `Mode: input → output; conditioning/control; execution context`. Example: `Mode: RGB-D interaction video → articulated digital twin with URDF/USD; egocentric reconstruction; simulator export`.
- **Method Summary:** compact textual summary of the method, organized as `[Pipeline] ... [Backbone] ...` when useful.
  - `[Pipeline]` should summarize the end-to-end workflow and link to the note-local pipeline/architecture figure when collected.
  - `[Backbone]` should name the core model family, representation, or control mechanism, and explain why that backbone is used.
  - Prefer paper terms over invented abstractions.
- **Pipeline Evidence:** link to the paper's original pipeline or architecture figure/table, preserving original numbering and a short source-caption phrase. Use a relative Markdown link, not a vault-root wikilink. Prefer a link to an Obsidian/Quartz-compatible evidence block anchor in the paper note where the caption and image/table appear together. For figure links, the target note must use the image-line block-id format described in `Evidence Caption Convention`. This cell may contain multiple links when the paper has both an overall pipeline and important submodule diagrams. Prefer method, architecture, framework, system overview, data pipeline, state-update, memory, reconstruction, or tool/action-space figures. Do not use a teaser/result figure as the only evidence unless no method/architecture asset exists; if a teaser must be used, label it explicitly as a fallback. If no clean asset exists, write `Not specified`.
- **Backbone / Component Tree:** one compact one-line skeleton of the method. Keep it scannable: main input representation → main component sequence → final representation/output. This is the short summary row.
- **Component / Representation Details:** a denser but still compact detail row for named modules, intermediate inputs/outputs, and representation types when the paper explicitly states them. Keep the workflow order correct. Use ordered clauses separated by `<br>` instead of stacking everything into one semicolon-heavy line, for example `1. **Video generation:** CogVideoX over latent video<br>2. **Tracking:** SpatialTracker gives dynamic 3D points<br>3. **Geometry:** Depth Pro / MoGe gives static points<br>4. **Output:** geometry-routed video and 3DGS reconstruction`. Bold the critical module, component, or representation name at the start of each clause. If an exact architecture/module figure exists, attach its relative evidence link in the same clause, using the standard `#^evidence-...` jump target. Include component names only when verified from the paper note, official PDF, project page, or collected method evidence. Use `Not specified` for missing names instead of guessing. Do not move the short one-line backbone summary into this row; keep both rows.
- **Short Takeaway:** one concise reason this method matters for Articulated World Models.

Keep this matrix high level. Detailed module explanations should stay in the individual paper note; this page should help the user choose which paper to open.

### Method Snapshot Structure Guidance

Use the following mental structure when writing `Method Summary` and `Backbone / Component Tree`:

```text
Task / Problem:
  What capability gap does the paper target?

Mode:
  Input → Output
  Conditioning / control signal
  Runtime or execution context when relevant

Method Summary:
  [Pipeline] figure-linked end-to-end flow in one short sentence
  [Backbone] core representation/model family/control mechanism in one short sentence

Backbone / Component Tree:
  core component
    → subcomponent or representation
      → how it is obtained / why it is used
```

Do not over-expand the tree in the matrix. If the explanation needs more than a few nested clauses, put the detailed explanation in the paper note and keep only the navigational skeleton in the matrix.

## Experiment / Test Protocol Matrix Format

Group by primary domain, then by paper. A paper may have multiple rows.

Use `Experiment / Test Protocol Matrix` rather than only `Benchmark Matrix`, because many rows are paper-internal experiments or ablations rather than public reusable benchmarks.

| Tested Ability | Experiment / Benchmark / Task | Compared With | Metric | Setting | Evidence in Note / Paper Table | What It Actually Tests | Evaluation Boundary / Limitation |
|---|---|---|---|---|---|---|---|

### Experiment Field Rules

- **Tested Ability:** use controlled keywords from `rules/articulated_wm_lens.md` section `8.1 Benchmark / Test Protocol Summary`.
- **Experiment / Benchmark / Task:** exact task, dataset, benchmark, evaluation suite, or original table caption. Use the paper's own wording when possible.
- **Compared With:** baselines, policy families, ablations, or data settings explicitly stated in the note; otherwise `Not specified`.
- **Metric:** exact metric name or `Not specified`. Do not leave this as a generic placeholder such as `paper-reported metrics in Table` when the table header, caption, note prose, or source table exposes the metric names.
- **Setting:** use controlled setting keywords from `rules/articulated_wm_lens.md`.
- **Evidence in Note / Paper Table:** point to the note-selected table/figure and preserve the original paper numbering. Prefer a relative Markdown link to an Obsidian/Quartz-compatible evidence block anchor in the paper note, for example `[Table 2 — pose and reconstruction](<../Domain/Paper/Paper.md#^evidence-source-table-02>)`, because this shows the caption and the rendered image/table together in Obsidian reading mode and on the public site. Figure evidence targets must use the image-line block-id format described in `Evidence Caption Convention`; table evidence should use that format when rendered as an image. If the evidence is not embedded in the note, link directly to the local asset only as a clearly labeled fallback, for example `[Table 2 — pose and reconstruction; direct asset fallback](<../Domain/Paper/images/source_table_02.png>)`. Keep labels compact; put the full source caption in the paper note, not in the matrix.
- **What It Actually Tests:** state the supported ability boundary conservatively.
- **Evaluation Boundary / Limitation:** one short clause saying what the experiment does not establish. Examples: `paper-internal benchmark only`, `qualitative demo, not policy success`, `sim-only; no real-world validation`, `perceptual metric, not physical correctness`.

### Public-Site Link Rule

This matrix is published through Quartz/Cloudflare. Use relative Markdown links from the matrix note, not vault-root wikilinks, for all paper and asset links.

Examples:

- Paper link: `[ArtiWorld](<../Articulated Digital Twin or Scene Generation/ArtiWorld/ArtiWorld.md>)`
- Asset link: `[Table 1 asset](<../Articulated Digital Twin or Scene Generation/ArtiWorld/images/source_table_01_tab_joint_metrics.png>)`

Do not use `[[Articulated_WM/...|Alias]]` in this matrix. Obsidian resolves that format locally, but Quartz may treat it as relative to `Metadata Guide` and generate public 404 links.

## Verification Protocol for Benchmark Rows

For every task/method snapshot or experiment row added for a new paper note:

1. Prefer rows based on the paper's original abstract, method section, original tables/figures, and experiment section, not on a generic generated summary.
2. Verify each row against the official PDF or source-extracted table/caption before adding it to the matrix.
3. Link the row to the local note asset when the pipeline/architecture/experiment table/figure has been collected under the paper note's `images/` folder.
4. Never link benchmark evidence to `tmp/DeepPaperNote` staging files. `tmp` may be used for recovery, but final evidence links must point to note-local `images/` assets or verified Markdown tables in the note.
5. Asset lookup must include source-rendered tables, manual screenshots, legacy `page_*fig_table*` crops, and figure-like/composite floats that the paper numbers as tables.
6. If a source-rendered table fails, retry recovery after checking common LaTeX causes such as custom column types, colors, `wraptable`, `siunitx`, `cleveref`, and paper-specific macros. If it still fails, use an existing manual screenshot or create a manual screenshot task rather than silently dropping the asset.
7. If the table is in the paper but no clean local asset exists, write `asset not linked in note images` and keep the row conservative.
8. If the existing note only has a high-level evaluation paragraph and no selected table/figure, use one fallback row at most and mark the evidence as `Articulated WM Lens §8; no selected table row verified yet`.
9. Do not infer exact baselines, metrics, or benchmark names from phrases such as `outperforms baselines`, `strong results`, or `effective`.
10. Distinguish paper-internal evaluation from public reusable benchmark availability in the resource matrix.
11. Preserve high-priority benchmark/evaluation names explicitly in the `Experiment / Benchmark / Task` or `Metric` field. Bold all named benchmark, dataset, simulator-suite, or evaluation-suite names mentioned in experiment rows so they are visually scannable, for example `**WorldScore**`, `**VBench**`, `**OmniFun4D**`, `**PartNet-Mobility**`, `**ScanNet++**`, `**RealEstate10K**`, or `**Tanks and Temples**`. Examples include `WorldScore`, `VBench`, `IELC`, `Q-Align`, `CLIP-IQA+`, `SPL`, `Success Rate`, `Chamfer Distance`, `F-Score`, `mIoU`, `PSNR`, `SSIM`, `LPIPS`, `FID`, and paper-defined named scores. Do not hide them behind a generic metric phrase.
12. Before finalizing the matrix, run `.agents/skills/deeppapernote/scripts/check_paper_resource_matrix.py` or grep for generic placeholders such as `paper-reported metrics`, `metrics listed in Table`, and `Not specified` in the metric column. Replace them when paper truth or a collected table asset supports exact names; keep `Not specified` only when the exact metric cannot be safely read.

## Truthfulness Rules

- Use only official sources and already verified note content.
- Benchmark rows must be grounded in paper truth: official PDF text, arXiv/source tables, publisher version, official project page, or official repository. Existing note prose can guide extraction but cannot override the paper.
- Do not infer public availability from paper experiments.
- Do not turn a paper-internal evaluation into a public reusable benchmark unless an official source provides the benchmark/assets/evaluation protocol.
- If a field is missing, write `Not specified` rather than guessing.
- If code is partially released but dataset/assets are not mentioned, write `Code Status: partial release` and `Dataset Status: Not specified`.
