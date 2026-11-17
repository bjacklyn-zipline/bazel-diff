# A Go dependency bump selects an unrelated Python test

This workspace complements [the fine-grained rules_go query failure](../fine_grained_rules_go_dev_dependencies/).
It demonstrates why we want narrower dependency tracking in a mixed Go/Python
repository, using real Gazelle, rules_go, Python proto rules, and pytest.

Tested with bazel-diff **v79.0.0** and Bazel **8.8.2** on Linux x86_64.
Bazelisk reads `.bazelversion`. Bazel 8 is used here because the transitive
rules_foreign_cc 0.10.1 dependency uses an API removed in Bazel 9.

## Two independent consumers

- `//:go_lib` imports `github.com/pkg/errors` through Gazelle's `go_deps` extension.
- `//:python_test` runs pytest against a generated Python protobuf message.
  It has no dependency on the Go library or `github.com/pkg/errors`.

The only change made by the reproduction is `github.com/pkg/errors` **v0.9.0
→ v0.9.1** in `go.mod`. Both checksums are already in `go.sum`, and all Python
sources and dependency versions stay unchanged.

## Reproduce

From the repository root, with Python 3 and Bazelisk (`bazel`) installed:

```bash
repro_tmp=$(mktemp -d)
curl -fL \
  https://github.com/Tinder/bazel-diff/releases/download/v79.0.0/bazel-diff-rust-linux-amd64 \
  -o "$repro_tmp/bazel-diff"
chmod +x "$repro_tmp/bazel-diff"
python3 tests/resources/workspaces/gazelle_go_change_python_test/reproduce.py \
  "$repro_tmp/bazel-diff"
```

The script hashes before/after in both modes, compares the results, and asserts:

| Target | Default hashing | With label-only Gazelle hashing |
|---|---|---|
| `//:go_lib` | Selected | Selected |
| `//:message_py_pb` | Selected | Not selected |
| `//:message_py` | Selected | Not selected |
| `//:python_test` | Selected | Not selected |

It restores `go.mod` even if a command fails. Hashes, logs, selected targets,
and `bazel-diff explain` output are saved in the printed temporary directory.
These are impact-selection results, not evidence of a Bazel action-cache miss.

The Python test itself also passes:

```bash
cd tests/resources/workspaces/gazelle_go_change_python_test
bazel --ignore_all_rc_files test //:python_test
```

## Why the Python test is selected

Gazelle owns the extension that generates the Go dependency repository.
Default hashing conservatively propagates changes from extension repositories
to their owner module and its module dependents. The Python proto rules reach
Gazelle and rules_go through this module dependency chain:

```text
rules_proto_grpc_python -> grpc -> envoy_api -> rules_go -> gazelle
                                           -> gazelle
```

The observed `bazel-diff explain` path takes Envoy's direct Gazelle edge:

```text
//external:com_github_pkg_errors
  -> //external:gazelle
  -> //external:envoy_api+
  -> //external:grpc+
  -> //external:rules_proto_grpc_python
  -> //:message_py_pb
  -> //:message_py
  -> //:python_test
```

This is module-level propagation; the shortest reported path does not need to
pass through rules_go. The Python test does not consume the changed Go package
through Bazel target dependencies. You can confirm the module path through
rules_go and the absence of a target path with:

```bash
bazel --ignore_all_rc_files mod path --from=rules_proto_grpc_python rules_go
bazel --ignore_all_rc_files query \
  'somepath(//:python_test, @com_github_pkg_errors//:errors)'
# The second command produces no target path.
```

## How this relates to fine-grained hashing

The flag that removes the unrelated Python selection in this fixture is:

```text
--labelOnlyModuleExtensions=@gazelle//:extensions.bzl%go_deps
```

Fine-grained hashing is a separate, complementary setting: it tracks concrete
rules_go and generated nogo dependencies, so narrowing Gazelle's broad owner
edges does not lose impact from Go analyzers and code generators. Those
implicit build-tool cases are not modeled by this fixture. The adjacent
workspace isolates the failure encountered when enabling
`--fineGrainedHashExternalRepos=@rules_go`.
