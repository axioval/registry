# Axioval registry

- `packages/` holds the entries. `scripts/index.py add` writes them; never edit
  one by hand and never replace a listed version.
- `scripts/index.py build` writes the site, in English and German.
- `scripts/tools.env` pins the MCS tool and the engine. When they change, CI
  verifies every entry with the new ones.
- No package gets a special place or trust, whoever owns it.

Run `python3 -m unittest discover -s tests`, `scripts/index.py verify` and
`npx --yes markdownlint-cli2@0.18.1`.
