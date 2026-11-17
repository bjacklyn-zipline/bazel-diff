# Fine-grained hashing loads rules_go development-only packages

Reproduced with bazel-diff **v79.0.0** and Bazel **9.3.2** on Linux x86_64.
Bazelisk reads the pinned Bazel version from `.bazelversion`.

The entire `MODULE.bazel` is:

```starlark
bazel_dep(name = "rules_go", version = "0.65.0")
```

`BUILD.bazel` contains only an empty filegroup. No Go SDK configuration,
application code, custom analyzer, or label-only extension flag is needed.

## Reproduce

From the repository root, with Bazelisk available as `bazel`:

```bash
cd tests/resources/workspaces/fine_grained_rules_go_dev_dependencies
repro_tmp=$(mktemp -d)
curl -fL \
  https://github.com/Tinder/bazel-diff/releases/download/v79.0.0/bazel-diff-rust-linux-amd64 \
  -o "$repro_tmp/bazel-diff"
chmod +x "$repro_tmp/bazel-diff"

# Succeeds.
"$repro_tmp/bazel-diff" generate-hashes \
  --workspacePath="$PWD" \
  --bazelStartupOptions=--ignore_all_rc_files \
  "$repro_tmp/baseline.json"

# Fails. The only added option is fine-grained hashing for rules_go.
"$repro_tmp/bazel-diff" generate-hashes \
  --workspacePath="$PWD" \
  --bazelStartupOptions=--ignore_all_rc_files \
  --fineGrainedHashExternalRepos=@rules_go \
  "$repro_tmp/fine-grained.json"
```

The second command exits with status 1 and reports Bazel query exit code 7:

```text
error loading package '@@rules_go+//docs'
No repository visible as '@stardoc' from repository '@@rules_go+'
```

## Why it fails

Fine-grained hashing adds `@rules_go//...:all-targets` to the query. That
loads the dependency's documentation and test packages even though no
workspace target uses them. `rules_go` declares `stardoc` with
`dev_dependency = True`, so it is unavailable when `rules_go` is a
non-root module. Its documentation package nevertheless loads it.

The missing repository is a consequence of expanding all packages in the
external repository, rather than a missing dependency of `//:example`.

## Expected behavior

Fine-grained hashing should work when an external dependency has unrelated
packages that require its development-only dependencies, without requiring
the caller to enumerate those packages using `--deleted_packages`.
