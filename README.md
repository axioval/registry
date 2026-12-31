# Axioval registry

An index of rule packages in the format of the
[Model Checking Specification](https://axioval.github.io/mcs/), at
[axioval.github.io/registry](https://axioval.github.io/registry/). For tools the
same is in [`index.json`](https://axioval.github.io/registry/index.json).

An entry names one version of a package: where its archive lies, the archive's
SHA-256, and the digest of each document in it. A rule set that pins a library
names it by id, version and digest, and the index finds the archive that has it.

Being listed says that the engine reads the package and that its own tests pass.
It says nothing about whether the rules fit a project, and gives no trust,
whoever publishes the package.

## List a package

Publish the archive at an `https` address whose content never changes, such as a
release. Then write its entry and open a pull request with it:

```bash
AXIOVAL=/path/to/axioval python3 scripts/index.py add https://example.org/rules-1.0.0.mcs
```

This downloads the archive, verifies it and writes the entry to `packages/`. It
needs the engine's program `axioval` and, for packages with Pkl sources,
[Pkl](https://pkl-lang.org/). Libraries a rule set pins have to be listed first,
and so do the mappings its tests name; the entry keeps their versions in `testedWith`.
CI does the same again. A listed version is never replaced; list a new version.

## Licence

The scripts are licensed under AGPL-3.0-or-later; see [LICENSE](LICENSE). Every
listed package states its own licence.
