#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 IObundle
# SPDX-License-Identifier: GPL-3.0-only

"""
Macro Placement Generator for LibreLane

Reads macro LEFs for dimensions, extracts instance paths from netlist,
computes perimeter-based placement with margins, outputs TCL for MACRO_PLACEMENT_CFG.

Usage:
    python3 generate_macro_placement.py --config config.json --netlist netlist.v --output macro_placement.tcl

Placement strategy (per research best practices):
  1. Sort macros by area (largest first)
  2. Place largest macros in core corners
  3. Place smaller macros along edges
  4. Point pins toward center (orientation N/S/FN/FS)
  5. Leave routing channels between macros and core edges
  6. Snap coordinates to reasonable grid
"""

import json
import re
import argparse
import sys
from pathlib import Path
from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass
class MacroInfo:
    name: str
    width: float  # microns
    height: float  # microns
    instances: List[str]  # instance paths in design


@dataclass
class PlacementResult:
    instance: str
    x: float  # microns
    y: float  # microns
    orientation: str = "N"


def parse_lef_size(lef_path: Path) -> Tuple[float, float]:
    """Extract SIZE from LEF file (SIZE width BY height ; in microns)."""
    content = lef_path.read_text()
    match = re.search(r'SIZE\s+([\d.]+)\s+BY\s+([\d.]+)\s*;', content)
    if not match:
        raise ValueError(f"Could not find SIZE in {lef_path}")
    width = float(match.group(1))
    height = float(match.group(2))
    return width, height


def extract_macro_instances(netlist_path: Path) -> Dict[str, List[str]]:
    """
    Extract macro instance paths from synthesized netlist.
    Returns dict: macro_name -> list of instance paths.
    """
    content = netlist_path.read_text()
    instances = {}

    for line in content.split('\n'):
        line = line.strip()
        # Match: macro_name \instance.path (...) ;
        # Yosys netlists use escaped identifiers with backslash
        match = re.match(r'(\w+)\s+(\S+)\s*\(', line)
        if match:
            cell_name = match.group(1)
            inst_name = match.group(2)
            # Strip leading backslash from escaped Verilog identifiers
            if inst_name.startswith('\\'):
                inst_name = inst_name[1:]
            if cell_name in instances:
                instances[cell_name].append(inst_name)
            else:
                instances[cell_name] = [inst_name]

    return instances


def generate_perimeter_placement(
    macros: Dict[str, Tuple[float, float, List[str]]],
    core_width: float,
    core_height: float,
    margin: float = 100.0,
    channel: float = 50.0,
) -> List[PlacementResult]:
    """
    Generate perimeter-based macro placement.

    Strategy:
      - Sort macros by area (largest first)
      - Place macros along bottom edge first (left to right), then stack vertically
      - If bottom edge is full, stack remaining macros above with channel spacing
      - Orientation N: pins face up toward center
      - Leave channel space between macros and core edges
      - Leave channel space between adjacent macros

    Args:
        macros: dict of macro_name -> (width, height, [instances])
        core_width: core width in microns
        core_height: core height in microns
        margin: margin from core edge in microns
        channel: channel space between macros in microns

    Returns:
        List of PlacementResult
    """
    # Collect all macro instances with their dimensions
    all_macros = []
    for macro_name, (width, height, inst_list) in macros.items():
        for inst in inst_list:
            all_macros.append((inst, width, height, macro_name))

    # Sort by area descending (largest first)
    all_macros.sort(key=lambda m: m[1] * m[2], reverse=True)

    placements: List[PlacementResult] = []

    # Bottom edge placement: start at (margin, margin), go left to right
    # If a macro doesn't fit on current row, start a new row above it
    bottom_x = margin
    bottom_y = margin
    row_height = 0.0
    max_y = core_height - margin

    for inst, width, height, macro_name in all_macros:
        # Check if macro fits on current row
        if bottom_x + width <= core_width - margin:
            # Place on current row (orientation N: pins face up toward center)
            placements.append(PlacementResult(inst, bottom_x, bottom_y, "N"))
            bottom_x += width + channel
            row_height = max(row_height, height)
        else:
            # Start new row above current row
            bottom_y += row_height + channel
            bottom_x = margin

            # Check if new row fits in core
            if bottom_y + height > max_y:
                # Fallback: center in remaining space
                x = (core_width - width) / 2
                y = (core_height - height) / 2
                placements.append(PlacementResult(inst, x, y, "N"))
                continue

            placements.append(PlacementResult(inst, bottom_x, bottom_y, "N"))
            bottom_x += width + channel
            row_height = height

    return placements


def estimate_core_area(
    macros: Dict[str, Tuple[float, float, List[str]]],
    stdcell_area_um2: float,
    utilization: float,
    margin: float = 100.0,
    channel: float = 50.0,
) -> Tuple[float, float]:
    """
    Estimate core dimensions ensuring macros fit with margin.

    Ensures the core is large enough to fit all macros on the perimeter
    without overlap, plus stdcells and routing channels.

    Args:
        macros: dict of macro_name -> (width, height, [instances])
        stdcell_area_um2: estimated standard cell area in um²
        utilization: target utilization percent (0-100)
        margin: margin from core edge in microns
        channel: channel space between macros in microns

    Returns:
        (core_width, core_height) in microns
    """
    all_macros = []
    for macro_name, (width, height, inst_list) in macros.items():
        for _ in inst_list:
            all_macros.append((width, height))

    total_macro_area = sum(w * h for w, h in all_macros)

    # Calculate minimum core size to fit all macros stacked on one edge
    # (worst case for width-limited placement)
    max_width = max(w for w, h in all_macros) if all_macros else 0
    total_height_stacked = sum(h for w, h in all_macros) + channel * (len(all_macros) - 1) if all_macros else 0

    # Core must be at least wide enough for the widest macro + 2*margin
    min_core_w = max_width + 2 * margin
    # Core must be tall enough for stacked macros + 2*margin
    min_core_h = total_height_stacked + 2 * margin

    # Area-based estimate
    total_area = total_macro_area + stdcell_area_um2
    area_based_side = (max(total_area / (utilization / 100.0), total_macro_area / 0.70)) ** 0.5

    # Use the larger of area-based or dimension-based
    core_w = max(area_based_side, min_core_w)
    core_h = max(area_based_side, min_core_h)

    return core_w, core_h


def main():
    parser = argparse.ArgumentParser(description="Generate macro placement TCL for LibreLane")
    parser.add_argument("--config", required=True, help="Path to LibreLane config.json")
    parser.add_argument("--netlist", required=True, help="Path to synthesized netlist (.v)")
    parser.add_argument("--output", required=True, help="Output TCL file path")
    parser.add_argument("--core-width", type=float, help="Core width in microns (optional)")
    parser.add_argument("--core-height", type=float, help="Core height in microns (optional)")
    parser.add_argument("--margin", type=float, default=100.0, help="Margin from core edge in microns")
    parser.add_argument("--channel", type=float, default=50.0, help="Channel space between macros in microns")
    parser.add_argument("--utilization", type=float, default=40.0, help="Target utilization percent")
    parser.add_argument("--stdcell-area", type=float, default=3_000_000.0, help="Estimated stdcell area in um²")
    args = parser.parse_args()

    config_path = Path(args.config)
    netlist_path = Path(args.netlist)
    output_path = Path(args.output)

    if not config_path.exists():
        print(f"Error: Config file not found: {config_path}")
        sys.exit(1)
    if not netlist_path.exists():
        print(f"Error: Netlist not found: {netlist_path}")
        sys.exit(1)

    with open(config_path) as f:
        config = json.load(f)

    macros_config = config.get("MACROS", {})
    if not macros_config:
        print("No MACROS found in config")
        sys.exit(1)

    # Extract instance paths from netlist
    instances = extract_macro_instances(netlist_path)
    print(f"Found macro instances in netlist: {instances}")

    # Build macro info dict: macro_name -> (width, height, [instances])
    macros = {}
    for macro_name, macro_config in macros_config.items():
        lef_path = Path(macro_config["lef"][0])
        width, height = parse_lef_size(lef_path)
        inst_list = instances.get(macro_name, [])
        macros[macro_name] = (width, height, inst_list)
        print(f"  {macro_name}: {width:.1f}x{height:.1f} µm, instances: {inst_list}")

    # Determine core dimensions
    if args.core_width and args.core_height:
        core_w, core_h = args.core_width, args.core_height
    else:
        core_w, core_h = estimate_core_area(
            macros, args.stdcell_area, args.utilization
        )

    print(f"Core area: {core_w:.0f} x {core_h:.0f} µm ({core_w * core_h / 1e6:.2f} mm²)")

    # Generate perimeter placement
    placements = generate_perimeter_placement(
        macros, core_w, core_h, args.margin, args.channel
    )

    # Write TCL
    with open(args.output, 'w') as f:
        f.write("# Auto-generated macro placement for LibreLane\n")
        f.write("# Format: instance x y orientation\n")
        f.write("# Coordinates in microns (internally scaled x1000 to nanometers)\n")
        f.write("\n")
        for p in placements:
            inst_escaped = p.instance.replace('\\', '\\\\')
            f.write(f"{inst_escaped} {p.x:.1f} {p.y:.1f} {p.orientation}\n")

    print(f"\nWritten {len(placements)} placements to {args.output}")
    for p in placements:
        print(f"  {p.instance} ({p.x:.1f}, {p.y:.1f}) {p.orientation}")


if __name__ == "__main__":
    main()