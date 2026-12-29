# Release process

```sh
python3 scripts/release.py --firmware /path/to/openstagebox-sd8-1.1.2.bit --firmware /path/to/openstagebox-s16-1.1.1.bit
```

or `OPENSTAGEBOX_ARTIFACTS=<folder of released files> make release`. Result: `build/release/files/`, with the Manager
of the current platform, the firmware `.bit` files (used alone by `tools/flashing/sd8_flash.py`, on Linux for example),
`release-manifest.json`, notices and `SHA256SUMS`. Run it on Windows and on macOS for both, and attach all the files
to the release.

The script stops if a file is missing, differs from its manifest, is not on the allowlist, or if a test fails. It
publishes nothing.

## Where each file comes from

| File | Source | Accepted when |
|---|---|---|
| firmware `.bit`, one per model | released file | SHA-256 equal to its manifest |
| LV1 module | built from `drivers/waves-lv1` | the SHA-256 of its 9 files equal to its manifest |
| icons, device definitions, manifests | `manager/resources` | on the allowlist of `prepare_resources.py` |

ISE writes the build time in the `.bit` header, so a rebuilt file never has the same SHA-256. `--rebuild-firmware`
compares the configuration data instead, and proves that the sources give the released firmware.

The LV1 module is reproducible with the compiler that made the release (mingw-w64, GCC 16.2.0). Another compiler gives
another DLL: use `--driver` with the reference bundle.

## New firmware or driver

1. Build, then test on hardware with an approved plan.
2. Change the version in the sources and write a new manifest. Describe in `validation` only what was tried with that
   exact file.
3. Update `compatible_drivers`, `compatible_firmware`, the [validation status](validation-status.md) and the changelog.
4. Run the release script on each platform, then the [hardware checklist](hardware-checklist.md).
5. Publishing is a separate, manual decision of the project owner.
