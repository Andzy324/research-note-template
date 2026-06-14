# Research Note Generation Rules

Use the DeepPaperNote workflow for research-paper notes unless the user explicitly asks otherwise.

## Shared Workflow

For every paper note:

1. Resolve paper metadata from official or primary sources.
2. Acquire the official PDF when available.
3. Extract evidence from the paper before writing claims.
4. Extract useful figures and tables as note-local assets.
5. Verify official project page, code, dataset, model, demo, and video links when available.
6. Write an Obsidian-compatible Markdown note in English unless requested otherwise.
7. Use note-local relative Markdown image links, for example `![Figure 3](images/source_fig_03.png)`.
8. Run `.agents/skills/deeppapernote/scripts/lint_note.py --language en --input NOTE.md` before finalizing when available.
9. Keep paper claims, cautious inference, and topic-specific interpretation clearly separated.

## Topic Rules

Each topic repo should define:

- `rules/topic_lens.md`: what this research collection cares about.
- `rules/taxonomy.md`: folder/domain taxonomy and controlled metadata values.
- `rules/contribution.md`: team contribution and review policy.

Use `rules/examples/articulated_wm_lens.example.md` only as an example of a topic-specific lens. Do not apply it automatically in unrelated topics.

## Public Sharing

Only publish allowlisted content. Do not publish private notes, meeting notes, raw temporary extraction files, API keys, credentials, local workspace state, or generated dependency folders.
