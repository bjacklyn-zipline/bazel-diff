"""Compare impact selection for a Go-only dependency bump."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bazel_diff", type=Path, help="Path to the v79.0.0 binary")
    args = parser.parse_args()
    binary = args.bazel_diff.resolve()
    workspace = Path(__file__).resolve().parent
    output = Path(tempfile.mkdtemp(prefix="gazelle-python-impact-"))
    go_mod = workspace / "go.mod"
    original = go_mod.read_bytes()
    if original.count(b"github.com/pkg/errors v0.9.0") != 1:
        raise RuntimeError("Expected the fixture's original pkg/errors v0.9.0 dependency")
    modes = {
        "default": [],
        "label-only": ["--labelOnlyModuleExtensions=@gazelle//:extensions.bzl%go_deps"],
    }

    def run(arguments, name):
        with (output / f"{name}.log").open("w") as log:
            subprocess.run(
                [str(binary), *arguments],
                cwd=workspace,
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )

    print(f"Logs and hashes: {output}", flush=True)
    try:
        for revision in ("before", "after"):
            if revision == "after":
                go_mod.write_bytes(original.replace(b"v0.9.0", b"v0.9.1"))
            for mode, flags in modes.items():
                name = f"{mode}-{revision}"
                run(
                    [
                        "generate-hashes",
                        f"--workspacePath={workspace}",
                        "--bazelStartupOptions=--ignore_all_rc_files",
                        f"--depEdgesFile={output / (name + '-edges.json')}",
                        *flags,
                        str(output / f"{name}.json"),
                    ],
                    name,
                )
        results = {}
        for mode in modes:
            selected = output / f"{mode}-impacted.txt"
            run(
                [
                    "get-impacted-targets",
                    f"--startingHashes={output / (mode + '-before.json')}",
                    f"--finalHashes={output / (mode + '-after.json')}",
                    f"--output={selected}",
                ],
                f"{mode}-selection",
            )
            results[mode] = [
                label
                for label in selected.read_text().splitlines()
                if label.startswith("//:")
            ]
        run(
            [
                "explain",
                f"--startingHashes={output / 'default-before.json'}",
                f"--finalHashes={output / 'default-after.json'}",
                f"--depEdgesFile={output / 'default-after-edges.json'}",
                "--target=//:python_test",
                f"--output={output / 'python-test-explanation.txt'}",
            ],
            "explain",
        )
        print(json.dumps(results, indent=2))
        (output / "results.json").write_text(json.dumps(results, indent=2) + "\n")
        assert "//:python_test" in results["default"]
        assert "//:python_test" not in results["label-only"]
        assert all("//:go_lib" in labels for labels in results.values())
    finally:
        go_mod.write_bytes(original)


if __name__ == "__main__":
    main()
