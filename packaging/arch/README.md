# Qiming Arch package

This recipe builds Qiming 0.4.0-rc.3 as the unsigned x86_64 package `0.4.0rc3-2`. The package installs the project CLI, read and write engines, and a read-only handoff command for ordinary Qiming projects. Both `qiming handoff` and the installed handoff program use the reader in `/usr/share/qiming/scripts/native-bin/`.

## Verify and rebuild

Place the Arch package, offline source archive, Arch recipe archive, portable Qiming ZIP and accompanying `qiming-v0.4.0-rc.3-SHA256SUMS.txt` in the same directory. Verify all four release assets, extract the recipe and build with the supplied offline source.

```sh
sha256sum --check qiming-v0.4.0-rc.3-SHA256SUMS.txt
tar -xzf qiming-0.4.0rc3-2-arch-recipe.tar.gz
cd qiming-0.4.0rc3-2-arch-recipe
python -B build-clean.py --source ../qiming-0.4.0rc3-2-source.tar.zst --out ../out --twice
sha256sum ../out/qiming-0.4.0rc3-2-x86_64.pkg.tar.zst
```

Run as a regular user on x86_64 Arch Linux with `base-devel`, `rust`, `python`, `python-yaml`, `pacman-contrib`, `bubblewrap` and `zstd` installed. Python 3.11 or later and working unprivileged user namespaces are required. The build copies the installed dependency closure of the first four packages and verifies copied toolchain files against pacman's local package manifests. Allow several gigabytes of temporary space. Package creation uses stock makepkg and fakeroot in a separate mount and network namespace. The two runs use fresh build directories, pinned inputs, a fixed timestamp and normalized source paths. The output SHA may change with the Arch toolchain. Inspect its versions using `bsdtar -xOf ../out/qiming-0.4.0rc3-2-x86_64.pkg.tar.zst .BUILDINFO`.

## Reconstruct the source archive

The two Cargo lockfiles pin 48 crates. The source archive supplies their original crate payloads, a minimal crates.io sparse index containing exactly the selected versions, and 93 allowlisted product inputs from Qiming commit `7a401037b74b2c47bb6b283c17c4132b2747d94b`. To independently reconstruct it, use that checkout and a directory of original crates named `<name>-<version>.crate`. Cargo's local registry cache can be populated using `cargo fetch --locked --manifest-path PATH/TO/Cargo.toml` for both manifests under `native/` on a connected machine. Set these variables to the resulting paths.

```sh
python -B prepare-source.py --product "$PRODUCT_CHECKOUT" --cache "$CRATE_CACHE" --out ../reconstructed
cmp ../reconstructed/qiming-0.4.0rc3-2-source.tar.zst ../qiming-0.4.0rc3-2-source.tar.zst
```

`product-inputs.sha256` records the exact product files. `registry-records.json` records the selected upstream crates.io index entries. The preparer checks each crate against its lockfile hash before constructing the offline registry. The build uses only that registry. The packaged seed comes from the product inputs, and the two native executables are compiled during the build.

## Installation and notices

Install in the intended Arch test system with `sudo pacman -U /path/to/qiming-0.4.0rc3-2-x86_64.pkg.tar.zst`. Verify installed paths with `pacman -Qk qiming`. Inside a registered ordinary project, run `qiming scope` and `qiming handoff` to read its scope and current task. The host's pacman signature policy applies to local unsigned packages.

The recipe includes the Qiming launcher and separately maintained Qiming ordinary-project handoff helper as project components under the package's MIT license. The helper's defaults resolve to the installed product. The installed MIT notice is at `/usr/share/licenses/qiming/LICENSE`. Upstream Rust licensing varies by crate. The matching notices, the Unicode case-folding data attribution and an index of the 48 crate hashes and declared licenses are installed in `/usr/share/licenses/qiming/third-party/`.
