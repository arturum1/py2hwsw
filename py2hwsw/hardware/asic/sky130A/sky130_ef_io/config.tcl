# SPDX-FileCopyrightText: 2026 IObundle
#
# SPDX-License-Identifier: GPL-3.0-only

# Sky130 EF IO pad library configuration for LibreLane 3.0.3
# Based on sky130_fd_io library and sky130_ef_io custom cells

# Pad cell library
set ::env(PAD_CELL_LIBRARY) sky130_fd_io

# Pad site definitions
set ::env(PAD_SITE_NAME) sky130_ef_io__gpiov2_pad
set ::env(PAD_CORNER_SITE_NAME) sky130_ef_io__corner_pad
set ::env(PAD_EDGE_SPACING) 0

# Pad dimensions (from LEF)
set ::env(PAD_SITE_WIDTH) 80
set ::env(PAD_SITE_HEIGHT) 198
set ::env(PAD_CORNER_SIZE) 200

# Power/Ground pins
set ::env(VDD_PIN) VPWR
set ::env(GND_PIN) VGND

# Bondpad - not available in sky130_fd_io
set ::env(PAD_BONDPAD_NAME) ""

# Pad fillers (standard cell fillers)
set ::env(PAD_FILLERS) "sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__fill_4 sky130_fd_sc_hd__fill_8"

# Corner cell
set ::env(PAD_CORNER) sky130_ef_io__corner_pad

# IO terminal placement for global placement
set ::env(PAD_PLACE_IO_TERMINALS) "sky130_ef_io__gpiov2_pad/PAD_A_NOESD_H"

# Bondpad offsets (not used since no bondpad)
# set ::env(PAD_BONDPAD_OFFSETS) ""

# Supply nets for pad power connections
set ::env(VDD_NETS) VPWR
set ::env(GND_NETS) VGND
