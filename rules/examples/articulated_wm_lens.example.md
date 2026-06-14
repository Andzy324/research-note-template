# Articulated World Model Lens Rule

Use this rule for paper notes related to Articulated World Models or adjacent topics, including navigable world models, indoor scene generation, articulated digital twins, simulation-ready assets, URDF/USD generation, functional scene graphs, 3DGS-based articulated modeling, egocentric interaction, and embodied AI.

Append the section below near the end of the note, preferably after `## Limitations` and before `## Personal Notes`. Preserve the original note structure, frontmatter, figures, tables, references, and existing sections.

Write only evidence-grounded claims. Use `Not specified` when the paper or note does not provide evidence. Separate explicit paper claims, cautious inference, and possible thesis extensions. Never turn a possible research idea into a claimed paper contribution.

## Formatting Requirements

- Use the grouped layout below. Keep the `## Articulated World Model Lens` heading.
- Use `###` headings for major groups and `####` headings for numbered subparts.
- Use bold field labels for key markers, for example `**State Update:** ...`.
- Prefer compact bullets with consistent labels over long paragraphs.
- Keep the comparison matrix as the final item.
- The section should read like a structured research card, not a flat essay.

## Required Section Template

## Articulated World Model Lens

### A. Scope and I/O

#### 1. Task Classification

- **Task Tags:** choose one or more of:
  - navigable world generation
  - indoor scene generation
  - articulated digital twin reconstruction
  - articulated asset generation
  - simulation-ready asset generation
  - functional scene graph construction
  - egocentric interaction modeling
  - 3DGS-based articulated modeling
  - action-conditioned world simulation
  - static-asset-to-articulated-asset conversion
  - other: [specify]
- **System Level:** explicitly state one or more of object-level, scene-level, world-level, asset-level, policy/control-level.
- **Ambiguity:** if the level is ambiguous, write `Ambiguous` and explain why.
- **Explicitly Shown:** what the paper or note directly supports.
- **Cautiously Inferred:** what follows from evidence but is not an explicit paper claim.
- **Possible Thesis Extension:** how the work could connect to the user's Articulated WM direction without presenting the extension as a paper contribution.

#### 2. Input / Output

- **Inputs:** list only concrete modalities supported by the note or paper evidence.
- **Outputs:** list only concrete modalities supported by the note or paper evidence.
- **Not Specified:** list expected but unsupported modalities, if relevant.

Input examples:
- text prompt
- single image
- multi-view images
- monocular video
- RGB-D video
- egocentric interaction video
- 3D mesh
- 3D scan
- 3DGS
- scene layout
- human demonstration
- robot trajectory
- language command

Output examples:
- image
- video
- mesh
- 3DGS
- part-aware mesh
- scene graph
- physical blueprint
- articulated parts
- joint parameters
- kinematic tree
- URDF
- USD
- XML
- simulator-ready asset
- updated world state

### B. Representation and State

#### 3. Representation

- **Core Representation:** identify the core representation.
- **Representation Levels:** mark applicable levels:
  - image/video-level
  - object-level 3D
  - part-level 3D
  - scene-level 3D
  - graph/symbolic level
  - latent memory level
  - physical/simulation level
- **Explicit vs Implicit:** state whether the representation is explicit, implicit, or hybrid.
- **Editing Support:** supported, partially supported, not supported, or `Not specified`.
- **Interaction Support:** supported, partially supported, not supported, or `Not specified`.
- **State Update:** supported, partially supported, not supported, or `Not specified`.
- **Simulator Execution:** supported, partially supported, qualitative demo only, not supported, or `Not specified`.
- **Representation Type:** rendering representation, physical representation, or hybrid representation.

#### 4. Dynamics / State

- **Temporal Evolution:** yes, no, partial, or `Not specified`.
- **Interaction Modeling:** yes, no, partial, or `Not specified`.
- **Persistent World Memory:** yes, no, partial, or `Not specified`.
- **Action-Conditioned State Change:** yes, no, partial, or `Not specified`.
- **Revisit Consistency:** yes, no, partial, or `Not specified`.
- **Controllable States:** open/closed, pulled/pushed, rotated/slid, other, none, or `Not specified`.
- **State Transition Model:** explicit, implicit, partial, not modeled, or `Not specified`.

### C. Articulation and Interaction

#### 5. Articulation Modeling

- **Modeled Components:** check whether the paper models:
  - part segmentation
  - movable/static decomposition
  - joint type
  - joint axis
  - joint pivot or origin
  - joint range or motion limit
  - joint state
  - parent-child relation
  - kinematic tree
  - handle or affordance region
  - collision geometry
  - material
  - mass
  - friction
  - contact parameters
  - other physical parameters
- **Articulation Form:** explicitly modeled, implicitly learned, inferred from observation, generated from priors, manually specified, or not modeled.
- **Evidence Boundary:** state which articulation details are supported by evidence and which are not.

Do not infer detailed articulation components from generic words such as `interactive` unless the note or paper provides evidence.

#### 6. Interaction / Action Interface

- **Action Input:** yes, no, optional, or `Not specified`.
- **Action Type:** camera trajectory, human interaction, robot action, language command, physical manipulation, no action input, or `Not specified`.
- **Supported Operations:** open, close, push, pull, rotate, slide, contact-rich manipulation, none, or `Not specified`.
- **Planning / Policy Usefulness:** supported, partially supported, claimed only, not evaluated, or `Not specified`.
- **Evidence Strength:** quantitative evaluation, qualitative demo only, claimed as motivation, not evaluated, or `Not specified`.

### D. Paradigm and Evaluation

#### 7. Generation vs Reconstruction

- **Paradigm:** classify as one or more of:
  - prompt-to-world generation
  - image-to-3D generation
  - observation-to-digital-twin reconstruction
  - static-asset-to-articulated-asset conversion
  - video/action-conditioned world simulation
  - retrieval/composition-based scene construction
  - hybrid generation and reconstruction
- **Evidence:** explain what in the note or paper supports this classification.
- **Not This:** briefly state one nearby paradigm that should not be overclaimed.

#### 8. Evaluation for Articulated WM

Use one compact bullet per dimension. Each bullet must include the evidence grade and a short note.

Allowed evidence grades:
- Strong quantitative evidence
- Some quantitative evidence
- Qualitative demo only
- Claimed but not evaluated
- Not evaluated
- Not applicable

Dimensions:
- **Visual Quality:**
- **3D Geometry Quality:**
- **Scene Consistency:**
- **Navigation Validity:**
- **Articulation Accuracy:**
- **Physical Plausibility:**
- **Simulation Readiness:**
- **Interaction Success:**
- **Robot Policy Transfer:**
- **Human/User Preference:**

Clearly separate benchmark metrics from demos.

#### 8.1 Benchmark / Test Protocol Summary

Use this subsection to translate paper evaluation into a compact, evidence-grounded experiment map. Keep it separate from paper/resource metadata and from the method snapshot. Do not include paper-basic-info fields such as project page, code, dataset, model, or resource-release status here.

When adding this subsection to a paper note, also add the corresponding resource row, task/method snapshot row, and paper-scoped experiment subsection to `Articulated_WM/Metadata Guide/Paper Resource and Experiment Matrix.md` according to `rules/paper_resource_matrix.md`.

Recommended table:

| Tested Ability | Experiment / Benchmark / Task | Compared With | Metric | Setting | Evidence in Note / Paper Table | What It Actually Tests | Evaluation Boundary / Limitation |
|---|---|---|---|---|---|---|---|

Recommended controlled keywords for `Tested Ability`:

- visual-quality
- 3d-geometry-quality
- scene-consistency
- navigation-validity
- articulation-accuracy
- physical-plausibility
- simulation-readiness
- interaction-success
- robot-policy-transfer
- sim-real-correlation
- data-scaling
- user-preference
- not-specified

Recommended controlled keywords for `Setting`:

- simulation
- real-world
- sim-to-real
- real-to-sim-to-real
- offline-evaluation
- qualitative-demo
- user-study
- ablation
- appendix-only
- not-specified

Field rules:

- **Tested Ability:** use one or more recommended ability keywords; add a short natural-language clarification only when needed.
- **Experiment / Benchmark / Task:** use the exact task, dataset, benchmark, evaluation suite, or original table caption stated by the paper.
- **Compared With:** list baselines, policy families, ablations, or data settings explicitly present in the note; otherwise write `Not specified`.
- **Metric:** use exact metric names such as Success Rate, SPL, Chamfer Distance, FID, mIoU, IoU, articulation error, preference rate, Pearson correlation, or `Not specified`. Preserve named benchmark or metric families explicitly, especially high-priority names such as `WorldScore`, `VBench`, `IELC`, `Q-Align`, `CLIP-IQA+`, `PSNR`, `SSIM`, `LPIPS`, `FID`, `F-Score`, and paper-defined named scores.
- **Setting:** use recommended setting keywords and clarify sim/real scope.
- **Evidence in Note / Paper Table:** point to Table/Figure numbers or a named section already present in the note. Preserve original paper numbering. Prefer linking to an Obsidian/Quartz-compatible evidence block anchor in the paper note where the caption and image/table appear together, e.g. `[Table 2 — pose and reconstruction](<../Domain/Paper/Paper.md#^evidence-source-table-02>)`. Figure evidence targets must put the HTML anchors immediately before the Markdown image embed and append the Obsidian block id to the image line itself, e.g. `![Figure 2](images/source_fig_02.png) ^evidence-source-fig-02-method`; do not use a standalone block-id line for figure images because Obsidian may report `Not found`. Table evidence should use the same image-line block-id format when rendered as an image; if the evidence is a Markdown table or callout without a single image embed line, use a standalone `^evidence-...` block id immediately before that evidence block. If the evidence is not embedded in the note, link directly to the local asset only as a clearly labeled fallback. Keep full source captions in the paper note next to the image/table asset rather than duplicating them in the matrix.
- **What It Actually Tests:** describe the supported ability boundary. Do not upgrade a qualitative demo into a benchmark or a paper-only experiment into a public reusable benchmark.
- **Evaluation Boundary / Limitation:** state one concise limitation of the evidence, such as `sim-only`, `paper-internal benchmark`, `qualitative demo`, `perceptual proxy`, or `does not test robot policy transfer`.

If the note does not contain enough information, keep the row conservative and write `Not specified`. Do not infer baselines, metrics, benchmark names, or public availability from vague phrases such as `outperforms`, `effective`, or `strong results`. However, do not use a generic placeholder such as `paper-reported metrics in Table` when exact metric names are visible in the paper table, source table, collected table asset, or verified note prose.

For newly generated notes, this table should be verified against paper truth: official PDF text, arXiv/source tables, publisher version, official project page, or official repository. Existing note prose can guide the summary, but the final benchmark row must match the original table/figure/experiment evidence.

### E. Thesis Positioning

#### 9. Limitation to Thesis Gap

- **Main Limitation:** concise evidence-grounded limitation.
- **Potential Thesis Gap:** concrete research opportunity; do not overclaim novelty.
- **Connection to My Articulated WM Direction:** why this paper matters for the user's thesis direction.

#### 10. Research-usefulness Classification

- **Classification:** choose one or more:
  - direct baseline
  - competing method
  - building block
  - representation reference
  - dataset/resource reference
  - evaluation reference
  - background reading
- **Rationale:** explain the classification in 2-4 sentences.

#### 11. Questions for Discussion

Write 3-5 technically specific questions that could be discussed with a supervisor or collaborator.

The questions should help clarify:
- project scope
- representation choice
- evaluation design
- thesis novelty
- implementation feasibility

#### 12. Comparison Matrix Row

End with a compact single-row table:

| Paper | Task | Input | Output | Representation | Articulation | Dynamics / State | Interaction Interface | Simulation Readiness | Main Gap | Relevance |
|---|---|---|---|---|---|---|---|---|---|---|

## Scientific Rigor Rules

- Never hallucinate missing details.
- Prefer `Not specified` over guessing.
- Do not equate visual plausibility with physical correctness.
- Do not equate articulated geometry with action-conditioned world modeling.
- Do not equate simulator export with robust simulation readiness unless evaluated.
- Do not claim scene-level capability from object-level results.
- Do not claim state persistence unless the paper explicitly models memory or revisit consistency.
- Separate paper contribution from possible thesis extension.
- When uncertain, write the uncertainty explicitly.
