# Site Publishing

This folder contains a Quartz setup for publishing allowlisted notes from the vault.

## Workflow

1. Add public-safe vault-relative paths to `site/publish-allowlist.txt`.
2. Run `bash site/scripts/build_public_site.sh`.
3. Review `site/content/` and `site/public/` before deployment.

Generated output and dependencies are ignored:

- `site/public/`
- `site/node_modules/`
- `site/.quartz-cache/`

Do not commit credentials, `.env` files, private notes, local workspace state, or temporary extraction workspaces.
