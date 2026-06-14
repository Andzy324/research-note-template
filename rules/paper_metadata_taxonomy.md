# Paper Metadata Taxonomy

Use this rule for research-paper notes when building the public paper knowledge graph.

## Purpose

Separate four concepts that were previously mixed inside `tags`:

1. **Content type**: what kind of note this is.
2. **Primary domain**: the stable folder-level grouping used to cluster papers.
3. **Paper type**: what kind of research contribution the paper makes.
4. **Topics**: technology or method keywords extracted from the paper itself.
5. **Research lens**: the user's thesis-oriented interpretation layer.

## Required Frontmatter Shape

```yaml
tags:
  - paper
primary_domain: indoor-scene-generation
paper_type:
  - method
topics:
  - text-to-3d
  - scene-graph
  - physics-aware-optimization
research_lens:
  - articulated-world-model
```

## Field Semantics

### `tags`

Use only broad content-type tags. For paper notes, keep:

```yaml
tags:
  - paper
```

Do not put technical topics, folder domains, or thesis lenses in `tags`.

### `primary_domain`

A single stable field derived from the paper's vault grouping or explicit user instruction.
Use lowercase kebab-case only.

For `articulated-object-modeling`, keep the primary domain stable and use `sub_domain` plus `modeling_paradigm` for the object-modeling split.

Current allowed values:

- `articulated-digital-twin-or-scene-generation`
- `articulated-object-modeling`
- `interactive-object-dynamics`
- `action-conditioned-world-simulation`
- `indoor-scene-generation`
- `navigable-world-model`

### `sub_domain`

Use this optional controlled field when a primary domain has a stable internal split. For Articulated Object Modeling, use one of:

- `articulated-gaussian-splatting`: reconstruction or modeling methods where 3D Gaussian Splatting, canonical Gaussians, or Gaussian deformation is the central articulated-object representation.
- `generative-articulated-assets`: methods that generate, reconstruct, or predict articulated assets through diffusion, feedforward reconstruction, program synthesis, physical annotation, URDF/XML-style asset construction, or other non-3DGS asset pipelines.

### `modeling_paradigm`

Use this optional field to preserve finer mechanism information inside `articulated-object-modeling`. Current canonical values include:

- `gaussian-reconstruction`
- `agentic-programmatic-generation`
- `feedforward-articulated-reconstruction`
- `feedforward-articulation-prediction`
- `single-image-physical-asset-generation`

### `paper_type`

A controlled list describing the contribution type, not the topic.
Use one or more of:

- `method`
- `system`
- `benchmark`
- `dataset`
- `survey`
- `analysis`
- `application`
- `resource`

Prefer `method` for algorithmic papers, `system` for multi-component pipelines or agentic frameworks, and `dataset` only when the dataset itself is a central contribution.

### `topics`

Controlled but extensible technical keywords extracted from paper evidence.
Use lowercase kebab-case only.
Avoid one-off synonyms when an existing canonical topic works.

Examples:

- `3d-generation`
- `3d-reconstruction`
- `3d-scene-generation`
- `3dgs`
- `4d-generation`
- `action-conditioned-world-model`
- `agentic-generation`
- `articulated-asset-generation`
- `articulated-gaussian-splatting`
- `articulated-object-reconstruction`
- `articulation-modeling`
- `deformable-object-modeling`
- `dynamic-4d-object-generation`
- `embodied-ai`
- `egocentric-interaction`
- `functional-scene-graph`
- `gaussian-splatting`
- `indoor-scene-generation`
- `interactive-4d-assets`
- `interactive-scene-generation`
- `latent-object-dynamics`
- `mesh-generation`
- `navigable-world-generation`
- `neural-simulation`
- `novel-view-synthesis`
- `open-set-generation`
- `object-dynamics`
- `physics-conditioned-generation`
- `physics-aware-optimization`
- `physical-asset-generation`
- `robotics-simulation`
- `scene-graph`
- `single-image-3d`
- `simulation-ready-assets`
- `text-to-3d`
- `urdf-generation`
- `video-diffusion`
- `video-generation`
- `world-generation`
- `world-reconstruction`

### `research_lens`

Use only thesis/research interpretation tags, for example:

- `articulated-world-model`
- `articulated-digital-twin`
- `navigable-world-model`
- `embodied-ai`

Do not use this field for claimed paper contributions unless the paper explicitly supports them.

## Alias Normalization

Normalize aliases before writing metadata:

| Alias | Canonical |
|---|---|
| `3D-generation` | `3d-generation` |
| `3D-reconstruction` | `3d-reconstruction` |
| `3D-world-generation` | `world-generation` |
| `3D-scene-state` | `scene-state-modeling` |
| `3d-gaussian-splatting` | `3dgs` |
| `gaussian-splatting` | `3dgs` |
| `articulated-3dgs` | `articulated-gaussian-splatting` |
| `articulated-gaussian-splatting` | `articulated-gaussian-splatting` |
| `digital-twin` | `articulated-digital-twin` when articulation/interaction is central; otherwise `digital-twin` |
| `indoor-scene` | `indoor-scene-generation` |
| `scene-generation` | `3d-scene-generation` |
| `agentic-framework` | `agentic-generation` |
| `simulation-ready-scenes` | `simulation-ready-assets` when simulator assets are central; otherwise `interactive-scene-generation` |
| `physical-3D-assets` | `physical-asset-generation` |
| `world-simulation` | `action-conditioned-world-model` when actions/trajectories are central; otherwise `world-generation` |

## Quartz Graph Projection

The source-vault `tags` field remains content-type only. The Quartz build layer projects structured metadata into virtual graph tags with prefixes:

- `primary_domain: indoor-scene-generation` -> `domain/indoor-scene-generation`
- `paper_type: [method, system]` -> `type/method`, `type/system`
- `topics: [3dgs]` -> `topic/3dgs`
- `research_lens: [articulated-world-model]` -> `lens/articulated-world-model`

The generic `paper` tag is hidden from the Quartz graph to avoid a meaningless hub node connecting every paper.

## User-Facing Explanation

### Why `paper` stays in `tags`

`paper` is a content-type tag. It means "this note is a research paper note." It should not describe the paper's technical topic.

### Why graph tags use prefixes

Quartz puts all tags into one namespace. Prefixes avoid ambiguity:

- `domain/...` = stable folder or collection grouping.
- `type/...` = what kind of research contribution the paper makes.
- `topic/...` = technical ideas extracted from the paper.
- `lens/...` = the user's thesis or research interpretation layer.

### Paper type meanings

- `type/method`: the paper proposes an algorithm, model, training objective, reconstruction method, generation method, or optimization mechanism.
- `type/system`: the paper proposes a multi-component system, pipeline, agentic framework, or end-to-end workflow.
- `type/dataset`: the paper contributes a dataset, benchmark, resource collection, or data-generation protocol as a central contribution.
- `type/survey`: the paper is mainly a survey or tutorial.
- `type/analysis`: the paper mainly analyzes, diagnoses, or evaluates a phenomenon rather than proposing a new method.
- `type/application`: the paper mainly applies existing methods to a concrete domain or task.
- `type/resource`: the paper mainly releases tools, models, assets, or infrastructure.

A paper can have multiple types. For example, a paper can be both `type/method` and `type/system` if it proposes a new model inside a full pipeline.

### Examples

```yaml
tags:
  - paper
primary_domain: indoor-scene-generation
paper_type:
  - method
  - system
topics:
  - text-to-3d
  - physics-aware-optimization
research_lens:
  - embodied-ai
```

Quartz graph projection:

```text
#paper
domain/indoor-scene-generation
type/method
type/system
topic/text-to-3d
topic/physics-aware-optimization
lens/embodied-ai
```

The generic `paper` node is hidden from the graph display, but the prefixed nodes remain visible for meaningful clustering.
