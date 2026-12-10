<!--
SPDX-FileCopyrightText: 2026 IObundle

SPDX-License-Identifier: GPL-3.0-only
-->

# ASIC flow (LibreLane)

This directory contains the files of the py2hwsw ASIC flow, which implements a
core/system from Verilog RTL to a GDSII layout using
[LibreLane](https://github.com/librelane/librelane) (the open source RTL-to-GDSII
flow, formerly known as OpenLane 2) and an open source PDK.

## Prerequisites

- `librelane` and `ciel` in the `PATH` (they are part of the py2hwsw nix
  environment, see `py2hwsw/lib/default.nix`).
- A PDK installed with `ciel`. This is a manual one-time step: neither the
  Makefile nor LibreLane installs the PDK automatically. Install and enable the
  version compatible with the `librelane` in use (the PDK hashes are in
  `pdk_hashes.yaml` inside the `librelane` package). Known-working versions:

  **Sky130A (SkyWater 130nm)**
  ```bash
  nix-shell --run "ciel fetch --pdk sky130A 8afc8346a57fe1ab7934ba5a6056ea8b43078e71"
  nix-shell --run "ciel enable --pdk sky130A 8afc8346a57fe1ab7934ba5a6056ea8b43078e71"
  ```

  **IHP SG13G2 (130nm)**
  ```bash
  nix-shell --run "ciel fetch --pdk ihp-sg13g2 c4b8b4e5e7a05f375cca3815d51b3a37721fbf5c"
  nix-shell --run "ciel enable --pdk ihp-sg13g2 c4b8b4e5e7a05f375cca3815d51b3a37721fbf5c"
  ```

  The PDK is installed under `~/.ciel` by default, or under `$PDK_ROOT` when
  that variable is set. Other PDK versions can be found in
  `pdk_hashes.yaml` inside the `librelane` package.

## Usage

From the root of a build directory:

```bash
make asic-build   # run the flow (RTL to GDSII)
make asic-drc     # re-run only the DRC steps
make asic-lvs     # re-run only the LVS step
make asic-sta     # re-run only the post-layout STA
make asic-gui     # open the layout in the KLayout GUI
make asic-sim     # gate-level simulation of the post-place-and-route netlist
make asic-report  # write the results table to the documentation
make asic-clean   # remove the run directories
```

Or, from the `py2hwsw/lib` directory (sets up the build directory and runs the
flow on the given core):

```bash
make asic-build CORE=iob_timer BUILD_DIR=timer
```

Results of a run are stored under `runs/<run tag>/`, and the final views
(GDSII, LEF, DEF, netlists, reports) under `runs/<run tag>/final/`.

## Padframe

By default (`ASIC_PADFRAME=1`), the setup generates `<top>_pads.v` and
`config_padframe.json`, and `asic-build` runs the LibreLane `chip` flow, which
places a pad ring around the core. Each logical RTL port is assigned to a pad
cell appropriate for the target PDK.

### Supported PDKs and Pad Profiles

| Feature | Sky130 (`sky130*`) | IHP SG13G2 (`ihp-sg13g2`) |
|---------|-------------------|---------------------------|
| Pad cell library | `sky130_ef_io` | `sg13g2_io` |
| Signal pad (in/out/inout) | `sky130_ef_io__gpiov2_pad` (bidirectional) | `sg13g2_IOPadIn` / `sg13g2_IOPadOut4mA` / `sg13g2_IOPadInOut4mA` |
| Power pads (VDD/VSS) | `sky130_ef_io__vccd_lvc_clamped_pad` etc. (connected to pins) | `sg13g2_IOPadVdd/Vss/IOVdd/IOVss` (no pins, marked `(* keep *)`) |
| Common analog supplies | VCCHIB, VDDA, VSSA, VCCD, VSSD, VDDIO, VSSIO | Merged: VPWR/VGND only |
| Bond pads | Enabled (`sky130_ef_io__bond_pad`) | **Disabled** (no `bondpad_70x70` in PDK) |
| IO terminal placement | `sky130_ef_io__gpiov2_pad/PAD` | `sg13g2_IOPadIn/pad`, `sg13g2_IOPadOut4mA/pad`, `sg13g2_IOPadInOut4mA/pad` |
| `PAD_CELL_LIBRARY` | `sky130_ef_io` | `sg13g2_io` |

### ⚠️ Sky130 Padframe Limitation

**Sky130 padframe is currently not functional** due to a PDK limitation.

The Sky130 PDK (`sky130_fd_io`) lacks **SITE definitions** in its LEF file
(`sky130_ef_io.lef`). LibreLane/OpenROAD requires SITE definitions for automated
pad ring placement (pad placement, corner alignment, filler insertion). The
Sky130 `sky130_ef_io.lef` contains pad MACROs with `CLASS PAD` but lacks SITE
definitions (unlike IHP's `sg13g2_ioSite`/`sg13g2_cornerSite`).

**Impact:**
- Sky130 **padless flow** (`ASIC_PADFRAME=0`) works perfectly: DRC/LVS clean, timing clean
- Sky130 **padframe flow** (`ASIC_PADFRAME=1`) fails at floorplan/pad placement stage
- This is a **PDK limitation**, not a Py2HWSW or LibreLane bug

**Workarounds:**
1. Use **Sky130 padless flow** and integrate into a larger design with external pad ring (e.g., Caravel, Tiny Tapeout)
2. Use **IHP SG13G2** for full padframe tapeout (fully functional)
3. Monitor upstream Sky130 PDK for SITE definition additions

To implement the original core without pads, set `ASIC_PADFRAME=0`:

```bash
make asic-build CORE=iob_timer BUILD_DIR=timer ASIC_PADFRAME=0
```

This selects `config.json` and the `classic` flow. `asic-sim` always builds and
simulates the padless netlist, because the RTL testbench drives the core ports
rather than the pad pins.

The pad-ring dimensions are derived from the number of pad sites required on
each side. Override them with `ASIC_PAD_GAP`, `ASIC_DIE_AREA`, and
`ASIC_CORE_AREA`, or with LibreLane configuration overrides in
`ASIC_EXTRA_FLAGS`, for example:

```bash
make asic-build ASIC_EXTRA_FLAGS="-c DIE_AREA='0 0 3000 3000' -c CORE_AREA='400 400 2600 2600'"
```

## Gate-level simulation

`make asic-sim` simulates the post-place-and-route netlist of the implemented
module with the core's testbench, using the standard cell simulation models of
the PDK (`hardware/asic/<PDK>/sim.mk`). The netlist is post-processed by
`gate_sim_prep.py`, which ties the power and ground nets of the place-and-route
netlist (which are top level ports, and are not part of the RTL version of the
module).

The testbench (`ASIC_TB`, by default `hardware/simulation/src/$(NAME)_tb.v`)
must instantiate the module that was implemented, and the simulation must be
driven by the same stimuli as in RTL simulation.

The top module of a core is not always the one that has a testbench: for
example, the testbench of `iob_timer` drives the sub-block `iob_timer_core`,
which has its own testbench (`iob_timer_core_tb.v`). In that case, implement
the sub-block for the gate-level simulation of the timer:

```bash
make asic-build CORE=iob_timer_core BUILD_DIR=timer_core
make -C timer_core/hardware/asic sim-run
```

## Configuration

`config.json` is generated during the setup of the build directory and holds the
design name, the Verilog sources, the clock port/period and the target
technology. `config_padframe.json` additionally selects the pad-ring wrapper,
pad cells, side assignments, and die/core areas. The following variables,
defined in this directory's `Makefile`, override the generated configuration:

| Variable        | Default value | Description                                       |
| --------------- | ------------- | ------------------------------------------------- |
| `ASIC_PADFRAME` | `1`           | Generate and implement the pad-ring wrapper (`0` for padless core) |
| `ASIC_PDK`      | `sky130A`     | PDK variant to implement for                      |
| `ASIC_SCL`      | PDK default   | Standard cell library to use                      |
| `CLOCK_PERIOD`  | `10`          | Clock period (ns) of the main clock domain         |
| `ASIC_FLOW`     | `chip`/`classic` | LibreLane flow, chosen from `ASIC_PADFRAME`    |
| `ASIC_RUN_TAG`  | core name     | Name of the run directory                         |
| `ASIC_JOBS`     | `4`           | Maximum number of threads/processes used          |
| `ASIC_TB`       | `$(NAME)_tb.v`| Testbench file used in gate-level simulation      |
| `ASIC_EXTRA_FLAGS` |            | Extra configuration overrides of the flow          |
| `ASIC_PAD_GAP`  | `2`           | Minimum gap between pad cells, in pad sites       |
| `ASIC_DIE_AREA` | auto          | Comma-separated die area overrides                |
| `ASIC_CORE_AREA`| auto          | Comma-separated core area overrides               |

Any other flow variable can be set in the generated configuration, or
overridden on the command line, for example:

```bash
make asic-build ASIC_EXTRA_FLAGS="-c FP_CORE_UTIL=50 -c PL_OPTIMIZE_MIRRORING=1"
```

Some of the values that `py2hwsw` sets by default deviate from the flow's
defaults because of issues observed with the open source PDKs:

| Variable                  | Value | Reason                                                                                  |
| ------------------------- | ----- | ---------------------------------------------------------------------------------------- |
| `MAX_FANOUT_CONSTRAINT`   | `16`  | Without it, the post-layout timing reports max slew violations on the slowest corners     |
| `IO_DELAY_CONSTRAINT`     | `10` / `20` | Percentage of the clock period for the I/O paths. The padless flow uses 10%; the padframe flow uses the PDK value of 20% |
| `FP_CORE_UTIL`            | `40`  | Leaves room for the buffers that the resizer inserts before detailed routing              |
| `PL_OPTIMIZE_MIRRORING`   | `0`   | Mirroring during detailed placement can leave overlaps that the flow cannot legalize     |
| `TIMING_VIOLATION_CORNERS` | `*` | The PDK defaults restrict the timing violation checkers to the typical corners, which hides violations at the slow/fast corners of the post-layout timing |

**IHP-specific defaults** (encoded in `asic_config_gen.py`):
| Variable | Value | Reason |
| -------- | ----- | ------ |
| `PDN_VOFFSET` / `PDN_HOFFSET` | `4` | PDK default 13.6 causes "Insufficient width" on small cores |
| `FP_CORE_UTIL` | `20` | Extra room for small designs |

The frequency reported by `make asic-report` is the one of the *constrained*
clock period, shortened by the worst setup slack of all corners. The intermediate
timing analysis of the flow only reports the typical corners, so the post-layout
signoff timing is the one to trust.

## Known Issues

- **Sky130 padframe DRC**: The upstream LibreLane 3.0.3 Sky130 padframe configuration has known DRC violations in the I/O ring. This is an upstream issue, not a Py2HWSW bug. Padless Sky130 flow is clean.
- **Sky130 padframe blocked**: **Sky130 padframe is not functional** due to missing SITE definitions in `sky130_fd_io` LEF. Padless Sky130 flow works perfectly. See "Sky130 Padframe Limitation" above.
- **Magic DRC runtime**: On large designs with heavy fill, Magic DRC (step 61) can take >1 hour. KLayout DRC is faster and runs first.
- **IHP simulation**: Gate-level ASIC simulation (`asic-sim`) is not yet implemented for IHP (missing `sim.mk`).

A core or a user can add or override settings by providing an `asic_build.mk`
file in this directory (it is included by the `Makefile`, if it exists), or by
providing a `hardware/asic/asic_setup.py` file in the core's directory (it is
executed at the end of the build directory setup, with the `setup_module`
variable referring to the core object, and can modify the generated
configurations).
