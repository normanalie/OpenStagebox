# Contributing

The project is released under the [PolyForm Noncommercial License 1.0.0](LICENSE) (see [LICENSES](LICENSES/README.md)).
By sending a contribution, you agree that it is released under the same licence. Issues, test reports and
documentation remarks are welcome.

## Most useful now

1. Results of the [hardware checklist](docs/developer/hardware-checklist.md) on a revision A SD8.
2. The USB identification, board pictures you took yourself, and FPGA reference of another stagebox.

Give the exact firmware, driver, Manager and LV1 versions, and what you observed. "Not tested" is a valid answer.

## Rules for a change

- Read [AGENTS.md](AGENTS.md): it applies to people too.
- Only contribute what you wrote or have the right to share. Never attach manufacturer firmware, manuals, decompiled
  code or captures that contain third-party data. Describe the behaviour in your own words.
- Run `make test`. State what was tested on hardware and what was not.
- One subject per pull request. Add an entry to [CHANGELOG.md](CHANGELOG.md).
