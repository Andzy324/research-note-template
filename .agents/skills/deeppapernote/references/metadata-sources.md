# Metadata Sources

Use the strongest available source first, but backfill aggressively.

## Preferred Order

1. user-provided exact source
2. local Zotero metadata and attachments
3. DOI resolution and publisher metadata
4. Semantic Scholar
5. OpenAlex
6. arXiv metadata
7. official project page and official GitHub repository for acceptance, venue, code, dataset, demo, and exact project URL metadata

## Required Fields to Attempt

- title
- authors
- affiliations
- year
- venue
- DOI
- source URL

## Optional Fields

- abstract
- code URL
- project URL
- dataset URL
- demo/video URL
- citation counts
- arXiv ID
- Zotero key

## Rules

- If the paper is already in the local Zotero library, treat Zotero as the identity anchor before doing title-based web resolution.
- If Zotero resolves the paper but does not expose a local attachment path, still use the Zotero metadata to avoid title ambiguity.
- Do not let a weaker internet title match override a confident Zotero hit.
- Always check for an official project page and official GitHub repository before final writing.
- Use official project pages and linked GitHub repositories as the preferred source for accepted venue and project/code links.
- If arXiv says only `arXiv preprint` but the official project page or GitHub README says `accepted by <venue>` or labels the paper with a venue badge, use that venue in the final note.
- Do not infer an exact project page by truncating a URL to an author homepage. Use the exact project URL from the official page, repository, or search result.
- Do not invent missing metadata.
- If a Chinese title is assistant-generated, mark it as a translation.
- Distinguish:
  - `not found`
  - `not provided by source`
  - `ambiguous`
