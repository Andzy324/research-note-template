# Research Note Template

Reusable public template for an Obsidian-based research note repository with:

- DeepPaperNote skill and scripts under `.agents/skills/deeppapernote/`
- shared paper-note rules under `rules/`
- a minimal Obsidian configuration under `.obsidian/`
- a Quartz publishing setup under `site/`

This repository is a template. It intentionally does not include private notes, generated Quartz output, temporary extraction workspaces, local caches, API keys, or personal workspace state.

## Setup

```bash
git clone <repo-url> ResearchNotes
cd ResearchNotes

cd site
npm ci
cd ..

python3 .agents/skills/deeppapernote/scripts/check_environment.py
```

Open the repository folder as an Obsidian vault.

## Create A Topic Repo

1. Copy or fork this template.
2. Replace `rules/topic_lens.template.md` with the topic-specific lens.
3. Add topic folders such as `Papers/`, `Projects/`, `Surveys/`, and `Assets/`.
4. Add publishable folders to `site/publish-allowlist.txt` only after checking public/private boundaries.

## Build The Site

```bash
bash site/scripts/build_public_site.sh
```

The site build copies allowlisted notes into `site/content/` and generates output under `site/public/`.
