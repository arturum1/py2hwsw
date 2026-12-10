#!/usr/bin/env python3

# SPDX-FileCopyrightText: 2026 IObundle
#
# SPDX-License-Identifier: GPL-3.0-only

"""Generate a pad-ring wrapper and its LibreLane Chip configuration."""

import copy
import json
import math
import os
import re
import subprocess

PAD_SIDE_NAMES = ("PAD_SOUTH", "PAD_EAST", "PAD_NORTH", "PAD_WEST")

SKY130_POWER_PADS = {
    "vccd": {
        "cell": "sky130_ef_io__vccd_lvc_clamped_pad",
        "pad_pin": "VCCD",
        "core_pin": "VCCD",
        "net": "VPWR",
        "width": 75,
    },
    "vssd": {
        "cell": "sky130_ef_io__vssd_lvc_clamped_pad",
        "pad_pin": "VSSD",
        "core_pin": "VSSD",
        "net": "VGND",
        "width": 75,
    },
    "vddio": {
        "cell": "sky130_ef_io__vddio_lvc_pad",
        "pad_pin": "VDDIO",
        "core_pin": "VDDIO",
        "net": "vddio",
        "width": 75,
    },
    "vssio": {
        "cell": "sky130_ef_io__vssio_lvc_pad",
        "pad_pin": "VSSIO",
        "core_pin": "VSSIO",
        "net": "vssio",
        "width": 75,
    },
    "vdda": {
        "cell": "sky130_ef_io__vdda_lvc_pad",
        "pad_pin": "VDDA",
        "core_pin": "VDDA",
        "net": "vdda",
        "width": 75,
    },
    "vssa": {
        "cell": "sky130_ef_io__vssa_lvc_pad",
        "pad_pin": "VSSA",
        "core_pin": "VSSA",
        "net": "vssa",
        "width": 75,
    },
}

SKY130_COMMON_SUPPLIES = {}

IHP_POWER_PADS = {
    "vdd": {"cell": "sg13g2_IOPadVdd", "width": 80},
    "vss": {"cell": "sg13g2_IOPadVss", "width": 80},
    "iovdd": {"cell": "sg13g2_IOPadIOVdd", "width": 80},
    "iovss": {"cell": "sg13g2_IOPadIOVss", "width": 80},
}

PDK_PROFILES = {
    "sky130": {
        "pad_cell": "sky130_ef_io__gpiov2_pad_wrapped",
        "pad_cell_library": "sky130_fd_io",
        "pad_width": 80,
        "pad_site_width": 80,
        "filler_width": 1,
        "corner_size": 200,
        "edge_spacing": 0,
        "core_margin": 400,
        "min_core_size": 1,
        "power_pads": SKY130_POWER_PADS,
        "common_supplies": SKY130_COMMON_SUPPLIES,
        "supply_nets": ["VPWR", "VGND", "vddio", "vssio", "vdda", "vssa"],
        "aux_nets": ["amuxbus_a", "amuxbus_b"],
        "signal_pad_cells": {},
        "signal_style": "sky130",
        "power_pad_ports": True,
        "connect_supplies": True,
        "keep_power_pads": False,
        "bondpads": False,
        "place_io_terminals": [
            "sky130_ef_io__gpiov2_pad/PAD_A_NOESD_H",
        ],
        "blackbox": False,
        "blackbox_filename": "",
        "ignore_disconnected_modules": ["sky130_ef_io__gpiov2_pad"],
    },

    "ihp-sg13g2": {
        "pad_cell": "sg13g2_IOPadInOut4mA",
        "pad_cell_library": "sg13g2_io",
        "pad_width": 80,
        "pad_site_width": 1,
        "filler_width": 1,
        "corner_size": 180,
        "edge_spacing": 140,
        "core_margin": 400,
        "min_core_size": 400,
        "power_pads": IHP_POWER_PADS,
        "common_supplies": {
            "vdd": "VPWR",
            "vss": "VGND",
            "iovdd": "VPWR",
            "iovss": "VGND",
        },
        "supply_nets": ["VPWR", "VGND"],
        "aux_nets": [],
        "signal_pad_cells": {
            "input": "sg13g2_IOPadIn",
            "output": "sg13g2_IOPadOut4mA",
            "inout": "sg13g2_IOPadInOut4mA",
        },
        "signal_style": "ihp",
        "power_pad_ports": False,
        "connect_supplies": False,
        "keep_power_pads": True,
        "keep_io_pads": True,
        "bondpads": False,
        "place_io_terminals": [
            "sg13g2_IOPadIn/pad",
            "sg13g2_IOPadOut4mA/pad",
            "sg13g2_IOPadInOut4mA/pad",
        ],
        "blackbox": False,
        "blackbox_filename": "",
        "ignore_disconnected_modules": ["sg13g2_IOPadIn", "sg13g2_IOPadOut4mA", "sg13g2_IOPadInOut4mA"],
    },
}

def get_pdk_profile(pdk):
    if pdk.startswith("sky130"):
        return PDK_PROFILES["sky130"]
    if pdk.startswith("ihp-sg13g2"):
        return PDK_PROFILES["ihp-sg13g2"]
    return None

def find_matching_paren(text, start):
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "(":
            depth += 1
        elif text[index] == ")":
            depth -= 1
            if depth == 0:
                return index
    return -1

def split_declarations(text):
    declarations = []
    start = 0
    depth = 0
    for index, char in enumerate(text):
        if char in "[(":
            depth += 1
        elif char in "])":
            depth -= 1
        elif char == "," and depth == 0:
            declarations.append(text[start:index])
            start = index + 1
    declarations.append(text[start:])
    return declarations

def get_module_info(verilog_path, module_name):
    with open(verilog_path) as file:
        content = file.read()
    match = re.search(rf"\bmodule\s+{re.escape(module_name)}\b", content)
    if not match:
        raise ValueError(f"Module '{module_name}' not found in '{verilog_path}'")

    header_end = content.find(");", match.start())
    if header_end == -1:
        raise ValueError(f"Malformed header of module '{module_name}'")
    header_end += 1
    header = content[match.start() : header_end]
    header = re.sub(r"//.*", "", header)

    after_name = content[match.end() : header_end]
    if re.match(r"\s*#\s*\(", after_name):
        param_open = content.find("(", match.end())
        param_close = find_matching_paren(content, param_open)
        if param_close == -1:
            raise ValueError(f"Malformed parameter list of module '{module_name}'")
        params_raw = re.sub(r"//.*", "", content[param_open + 1 : param_close]).strip()
        port_open = content.find("(", param_close + 1)
    else:
        params_raw = ""
        port_open = content.find("(", match.end())
    port_close = find_matching_paren(content, port_open)
    if port_close == -1:
        raise ValueError(f"Malformed port list of module '{module_name}'")

    ports = []
    port_text = re.sub(r"//.*", "", content[port_open + 1 : port_close])
    for declaration in split_declarations(port_text):
        match_port = re.match(
            r"^\s*(input|output|inout)\s*(?:(?:wire|reg|logic)\s+)?(\[[^\]]*\])?\s*([A-Za-z_]\w*)\s*$",
            declaration,
            flags=re.DOTALL,
        )
        if match_port:
            direction, width, name = match_port.groups()
            ports.append(
                {
                    "name": name,
                    "direction": direction,
                    "width": re.sub(r"\s+", " ", width.strip()) if width else "",
                }
            )

    includes = re.findall(r'`include\s+"([^"]+)"', content[: match.start()])
    return includes, params_raw, ports

def get_macros(verilog_dir, includes):
    macros = {}
    for include in includes:
        include_path = os.path.join(verilog_dir, include)
        if not os.path.isfile(include_path):
            continue
        with open(include_path) as file:
            content = file.read()
        for match in re.finditer(r"`define\s+(\w+)(?:\s+([^\n]*))?", content):
            value = re.sub(r"//.*", "", match.group(2) or "1").strip()
            macros[match.group(1)] = value
    return macros

def get_parameters(params_raw, macros):
    parameters = {}
    for match in re.finditer(
        r"\bparameter\s+([A-Za-z_]\w*)\s*=\s*([^,)]+)", params_raw, flags=re.DOTALL
    ):
        parameters[match.group(1)] = match.group(2).strip()
    resolved = {}
    for _ in range(len(parameters) + 1):
        for name, expression in parameters.items():
            if name in resolved:
                continue
            value = evaluate_expression(expression, macros, resolved)
            if value is not None:
                resolved[name] = value
    return list(parameters), resolved

def evaluate_expression(expression, macros, parameters):
    value = expression.strip()
    for _ in range(10):
        previous = value
        value = re.sub(
            r"`([A-Za-z_]\w*)",
            lambda match: str(macros.get(match.group(1), match.group(0))),
            value,
        )
        for name, parameter_value in parameters.items():
            value = re.sub(rf"\b{re.escape(name)}\b", str(parameter_value), value)
        if value == previous:
            break
    value = value.replace(" ", "")
    if not re.fullmatch(r"[0-9+\-*/()%]+", value):
        return None
    try:
        return int(eval(value, {"__builtins__": {}}, {}))
    except (ArithmeticError, SyntaxError):
        return None

def get_port_range(port, macros, parameters):
    if not port["width"]:
        return 0, 0
    match = re.match(r"\[\s*(.+)\s*:\s*(.+)\s*\]", port["width"])
    if not match:
        return None, None
    high = evaluate_expression(match.group(1), macros, parameters)
    low = evaluate_expression(match.group(2), macros, parameters)
    return high, low

def get_port_width(port, macros, parameters):
    high, low = get_port_range(port, macros, parameters)
    if high is None or low is None:
        return None
    return high - low + 1

def _get_port_low_bit(port, macros, parameters):
    _, low = get_port_range(port, macros, parameters)
    return low or 0

def unique_name(base, used):
    name = base
    while name in used:
        name += "_pad"
    used.add(name)
    return name

def common_supply_connections(profile, exclude=()):
    return [
        (pin, net)
        for pin, net in profile["common_supplies"].items()
        if pin not in exclude
    ]

def write_pad_blackbox(asic_dir, profile):
    common = list(profile["common_supplies"])
    gpio_inputs = [
        "OUT",
        "OE_N",
        "HLD_H_N",
        "ENABLE_H",
        "ENABLE_INP_H",
        "ENABLE_VDDA_H",
        "ENABLE_VSWITCH_H",
        "ENABLE_VDDIO",
        "INP_DIS",
        "IB_MODE_SEL",
        "VTRIP_SEL",
        "SLOW",
        "HLD_OVR",
        "ANALOG_EN",
        "ANALOG_SEL",
        "ANALOG_POL",
    ]
    gpio_outputs = ["IN", "IN_H", "TIE_HI_ESD", "TIE_LO_ESD"]
    gpio_inouts = common + [
        "PAD",
        "PAD_A_NOESD_H",
        "PAD_A_ESD_0_H",
        "PAD_A_ESD_1_H",
    ]
    lines = [
        "// SPDX-FileCopyrightText: 2026 IObundle",
        "//",
        "// SPDX-License-Identifier: GPL-3.0-only",
        "`default_nettype none",
        "",
    ]

    def add_module(name, ports, declarations):
        lines.append("(* blackbox *)")
        lines.append(f"module {name} (")
        for port in ports[:-1]:
            lines.append(f"  {port},")
        lines.append(f"  {ports[-1]}")
        lines.append(");")
        lines.extend(declarations)
        lines.append("endmodule")
        lines.append("")

    gpio_ports = gpio_inputs + ["DM"] + gpio_outputs + gpio_inouts
    gpio_declarations = [f"  input {pin};" for pin in gpio_inputs]
    gpio_declarations.append("  input [2:0] DM;")
    gpio_declarations.extend(f"  output {pin};" for pin in gpio_outputs)
    gpio_declarations.extend(f"  inout {pin};" for pin in gpio_inouts)
    add_module(profile["pad_cell"], gpio_ports, gpio_declarations)

    for spec in profile["power_pads"].values():
        ports = common.copy()
        ports.insert(ports.index(spec["core_pin"]) + 1, spec["pad_pin"])
        declarations = [f"  inout {pin};" for pin in ports]
        add_module(spec["cell"], ports, declarations)

    lines.append("`default_nettype wire")
    path = os.path.join(asic_dir, profile["blackbox_filename"])
    with open(path, "w") as file:
        file.write("\n".join(lines) + "\n")
    return path

def pad_connections(pin, net):
    return f".{pin}({net})" if net is not None else f".{pin}()"

def padring_side_valid(side_width, pads, min_gap, filler_width):
    total_width = sum(pad["width"] for pad in pads)
    count = len(pads)
    fill = side_width - total_width
    if fill < min_gap * (count + 1):
        return False
    between = math.floor(fill / (count + 1) / filler_width) * filler_width
    edge = (fill - between * (count - 1)) / 2
    scaled = edge / filler_width
    return abs(scaled - round(scaled)) < 1e-6

def die_side_for_pads(pad_groups, gap_sites, profile):
    filler_width = profile["filler_width"]
    corner_size = profile["corner_size"]
    edge_spacing = profile["edge_spacing"]
    core_margin = profile["core_margin"]
    min_gap = gap_sites * profile["pad_site_width"]
    side_width = max(
        [2 * core_margin + profile["min_core_size"] - 2 * (corner_size + edge_spacing)]
        + [
            sum(pad["width"] for pad in pads) + min_gap * (len(pads) + 1)
            for pads in pad_groups
        ]
    )
    for _ in range(10000):
        if all(
            padring_side_valid(side_width, pads, min_gap, filler_width)
            for pads in pad_groups
        ):
            return int(round(side_width + 2 * (corner_size + edge_spacing)))
        side_width += filler_width
    raise ValueError("Could not compute a pad-ring-compliant die area")

def asic_padframe_gen(core, config, pdk="sky130A"):
    profile = get_pdk_profile(pdk)
    if profile is None:
        print(f"Padframe generation is not supported for PDK '{pdk}'.")
        return None

    # Sky130 padframe limitation warning
    if pdk.startswith("sky130"):
        import warnings
        warnings.warn(
            "Sky130 padframe (ASIC_PADFRAME=1) is not functional due to missing "
            "SITE definitions in Sky130 PDK (sky130_fd_io LEF lacks SITE definitions). "
            "Padless flow (ASIC_PADFRAME=0) works correctly. "
            "Use IHP SG13G2 for full padframe tapeout, or Sky130 padless flow with "
            "external pad ring integration (e.g., Caravel, Tiny Tapeout).",
            UserWarning,
            stacklevel=2
        )

    asic_dir = os.path.join(core.build_dir, "hardware", "asic")
    top_name = config["DESIGN_NAME"]
    if top_name.endswith("_asic"):
        verilog_dir = asic_dir
    else:
        verilog_dir = os.path.join(core.build_dir, "hardware", "src")
    verilog_path = os.path.join(verilog_dir, f"{top_name}.v")
    if not os.path.isfile(verilog_path):
        print(f"Padframe generation skipped: '{verilog_path}' not found.")
        return None

    includes, params_raw, ports = get_module_info(verilog_path, top_name)
    macros = get_macros(verilog_dir, includes)
    param_names, parameters = get_parameters(params_raw, macros)
    for port in ports:
        width = get_port_width(port, macros, parameters)
        if width is None or width < 1:
            print(
                f"Padframe generation skipped: cannot resolve width of port "
                f"'{port['name']}'."
            )
            return None
        port["bit_width"] = width
        port["low_bit"] = _get_port_low_bit(port, macros, parameters)

    wrapper_name = f"{top_name}_pads"
    used_names = {port["name"] for port in ports}
    used_names.add(wrapper_name)

    core_nets = {}
    for port in ports:
        core_nets[port["name"]] = unique_name(port["name"] + "_core", used_names)

    power_ports = {}
    if profile["power_pad_ports"]:
        for name in profile["power_pads"]:
            power_ports[name] = unique_name(f"{name}_pad", used_names)

    supply_nets = list(profile["supply_nets"])
    for net in supply_nets:
        if net in used_names:
            print(f"Padframe generation skipped: supply net '{net}' is already used.")
            return None
        used_names.add(net)
    for net in profile["aux_nets"]:
        if net in used_names:
            print(f"Padframe generation skipped: net '{net}' is already used.")
            return None
        used_names.add(net)

    signal_pads = []
    for port in ports:
        base = unique_name("pad_" + port["name"], used_names)
        pad_cell = profile["signal_pad_cells"].get(
            port["direction"], profile["pad_cell"]
        )
        for bit in range(port["bit_width"]):
            instance = base if port["bit_width"] == 1 else f"{base}_{bit}"
            bit_index = port["low_bit"] + bit
            pad_net = (
                port["name"]
                if port["bit_width"] == 1
                else f"{port['name']}[{bit_index}]"
            )
            core_net = (
                core_nets[port["name"]]
                if port["bit_width"] == 1
                else f"{core_nets[port['name']]}[{bit_index}]"
            )
            signal_pads.append(
                {
                    "instance": instance,
                    "cell": pad_cell,
                    "width": profile["pad_width"],
                    "pad_net": pad_net,
                    "core_net": core_net,
                    "direction": port["direction"],
                }
            )

    power_pad_list = []
    for name, spec in profile["power_pads"].items():
        pad = {
            "instance": unique_name("pad_" + name, used_names),
            "cell": spec["cell"],
            "width": spec["width"],
            "spec": spec,
        }
        if profile["power_pad_ports"]:
            pad["pad_net"] = power_ports[name]
        power_pad_list.append(pad)

    side_pads = [list(group) for group in _split_pads(signal_pads, 4)]
    for index, pad in enumerate(power_pad_list):
        side_pads[index % len(PAD_SIDE_NAMES)].append(pad)

    gap_sites = int(os.environ.get("ASIC_PAD_GAP", 2))
    horizontal_count = [side_pads[0], side_pads[2]]
    vertical_count = [side_pads[1], side_pads[3]]
    die_width = die_side_for_pads(horizontal_count, gap_sites, profile)
    die_height = die_side_for_pads(vertical_count, gap_sites, profile)
    core_margin = profile["core_margin"]
    if die_width <= 2 * core_margin or die_height <= 2 * core_margin:
        print("Padframe generation skipped: die area is too small for the core.")
        return None

    if "ASIC_DIE_AREA" in os.environ:
        die_area = [
            int(value.strip()) for value in os.environ["ASIC_DIE_AREA"].split(",")
        ]
    else:
        die_area = [0, 0, die_width, die_height]
    if "ASIC_CORE_AREA" in os.environ:
        core_area = [
            int(value.strip()) for value in os.environ["ASIC_CORE_AREA"].split(",")
        ]
    else:
        core_area = [
            core_margin,
            core_margin,
            die_area[2] - core_margin,
            die_area[3] - core_margin,
        ]

    lines = [
        # REUSE-IgnoreStart
        "// SPDX-FileCopyrightText: 2026 IObundle",
        "//",
        "// SPDX-License-Identifier: GPL-3.0-only",
        "//",
        # REUSE-IgnoreEnd
        "`timescale 1ns / 1ps",
    ]
    lines.extend(f'`include "{include}"' for include in includes)
    lines.append("")
    if params_raw:
        lines.append(f"module {wrapper_name} #(")
        lines.extend(f"   {line.strip()}" for line in params_raw.splitlines())
        lines.append(") (")
    else:
        lines.append(f"module {wrapper_name} (")

    wrapper_ports = []
    for port in ports:
        width = f" {port['width']}" if port["width"] else ""
        wrapper_ports.append(f"   inout{width} {port['name']}")
    for port_name in power_ports.values():
        wrapper_ports.append(f"   inout {port_name}")
    for index, wrapper_port in enumerate(wrapper_ports):
        comma = "" if index == len(wrapper_ports) - 1 else ","
        lines.append(f"{wrapper_port}{comma}")
    lines.append(");")
    lines.append("")

    for net in supply_nets + profile["aux_nets"]:
        lines.append(f"   wire {net};")
    for port in ports:
        width = f" {port['width']}" if port["width"] else ""
        lines.append(f"   wire{width} {core_nets[port['name']]};")
    lines.append("")

    if param_names:
        lines.append(f"   {top_name} #(")
        for index, name in enumerate(param_names):
            comma = "" if index == len(param_names) - 1 else ","
            lines.append(f"      .{name}({name}){comma}")
        lines.append("   ) core_inst (")
    else:
        lines.append(f"   {top_name} core_inst (")
    for index, port in enumerate(ports):
        comma = "" if index == len(ports) - 1 else ","
        lines.append(f"      .{port['name']}({core_nets[port['name']]}){comma}")
    lines.append("   );")
    lines.append("")

    for pad in power_pad_list:
        spec = pad["spec"]
        if profile["connect_supplies"] and profile["power_pad_ports"]:
            connections = common_supply_connections(
                profile, exclude=(spec["core_pin"],)
            )
            connections.extend(
                [(spec["pad_pin"], pad["pad_net"]), (spec["core_pin"], spec["net"])]
            )
        elif profile["connect_supplies"]:
            connections = common_supply_connections(profile)
        else:
            connections = []
        keep = "(* keep *) " if profile["keep_power_pads"] else ""
        lines.append(f"   {keep}{spec['cell']} {pad['instance']} (")
        for pin, net in connections:
            lines.append(f"      {pad_connections(pin, net)},")
        if connections:
            lines[-1] = lines[-1][:-1]
        lines.append("   );")
        lines.append("")

    for pad in signal_pads:
        if profile["signal_style"] == "ihp":
            connections = []
            if profile["connect_supplies"]:
                connections.extend(common_supply_connections(profile))
            connections.append(("pad", pad["pad_net"]))
            if pad["direction"] == "output":
                connections.append(("c2p", pad["core_net"]))
            elif pad["direction"] == "input":
                connections.append(("p2c", pad["core_net"]))
            else:
                connections.extend(
                    [
                        ("c2p", pad["core_net"]),
                        ("c2p_en", "1'b0"),
                        ("p2c", pad["core_net"]),
                    ]
                )
        else:
            output_mode = pad["direction"] == "output"
            connections = common_supply_connections(profile)
            connections.extend(
                [
                    ("PAD", pad["pad_net"]),
                    ("IN", None if output_mode else pad["core_net"]),
                    ("OUT", pad["core_net"] if output_mode else "1'b0"),
                    ("OE_N", "1'b0" if output_mode else "1'b1"),
                    ("DM", "3'b110" if output_mode else "3'b001"),
                    ("INP_DIS", "1'b1" if output_mode else "1'b0"),
                    ("HLD_H_N", "1'b1"),
                    ("ENABLE_H", "1'b1"),
                    ("ENABLE_INP_H", "1'b0"),
                    ("ENABLE_VDDA_H", "1'b1"),
                    ("ENABLE_VSWITCH_H", "1'b0"),
                    ("ENABLE_VDDIO", "1'b1"),
                    ("IB_MODE_SEL", "1'b0"),
                    ("VTRIP_SEL", "1'b0"),
                    ("SLOW", "1'b0"),
                    ("HLD_OVR", "1'b0"),
                    ("ANALOG_EN", "1'b0"),
                    ("ANALOG_SEL", "1'b0"),
                    ("ANALOG_POL", "1'b0"),
                    ("PAD_A_NOESD_H", None),
                    ("PAD_A_ESD_0_H", None),
                    ("PAD_A_ESD_1_H", None),
                    ("IN_H", None),
                    ("TIE_HI_ESD", None),
                    ("TIE_LO_ESD", None),
                ]
            )
        keep = "(* keep *) " if profile.get("keep_io_pads") else ""
        lines.append(f"   {keep}{pad["cell"]} {pad["instance"]} (")
        for pin, net in connections:
            lines.append(f"      {pad_connections(pin, net)},")
        lines[-1] = lines[-1][:-1]
        lines.append("   );")
        lines.append("")

    lines.append("endmodule")
    lines.append("")
    wrapper_path = os.path.join(asic_dir, f"{wrapper_name}.v")
    with open(wrapper_path, "w") as file:
        file.write("\n".join(lines))
    try:
        subprocess.run(
            ["verible-verilog-format", "--inplace", wrapper_path],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass

    pad_config = copy.deepcopy(config)
    pad_config["DESIGN_NAME"] = wrapper_name
    pad_config["IO_DELAY_CONSTRAINT"] = 20
    pad_config["PAD_CELL_LIBRARY"] = profile["pad_cell_library"]
    if not profile["bondpads"]:
        pad_config["PAD_BONDPAD_NAME"] = None
    if profile["place_io_terminals"]:
        pad_config["PAD_PLACE_IO_TERMINALS"] = profile["place_io_terminals"]
    pad_config["FP_SIZING"] = "absolute"
    pad_config["DIE_AREA"] = die_area
    pad_config["CORE_AREA"] = core_area
    pad_config["RUN_LINTER"] = False
    ignore_disconnected_modules = pad_config.get("IGNORE_DISCONNECTED_MODULES") or []
    if isinstance(ignore_disconnected_modules, str):
        ignore_disconnected_modules = [ignore_disconnected_modules]
    ignore_disconnected_modules = list(ignore_disconnected_modules)
    for module in profile["ignore_disconnected_modules"]:
        if module not in ignore_disconnected_modules:
            ignore_disconnected_modules.append(module)
    pad_config["IGNORE_DISCONNECTED_MODULES"] = ignore_disconnected_modules
    pad_config["RUN_ANTENNA_REPAIR"] = False
    if profile["blackbox"]:
        write_pad_blackbox(asic_dir, profile)
        blackbox_model = f"dir::{profile['blackbox_filename']}"
        verilog_models = pad_config.get("EXTRA_VERILOG_MODELS") or []
        if isinstance(verilog_models, str):
            verilog_models = [verilog_models]
        verilog_models = list(verilog_models)
        if blackbox_model not in verilog_models:
            verilog_models.append(blackbox_model)
        pad_config["EXTRA_VERILOG_MODELS"] = verilog_models
    for name, pads in zip(PAD_SIDE_NAMES, side_pads):
        pad_config[name] = [pad["instance"] for pad in pads]

    pad_config_path = os.path.join(asic_dir, "config_padframe.json")
    with open(pad_config_path, "w") as file:
        json.dump(pad_config, file, indent=4)
        file.write("\n")
    print(f"Padframe configuration written to '{pad_config_path}'.")
    return pad_config_path

def _split_pads(pads, groups):
    result = [[] for _ in range(groups)]
    per_group = math.ceil(len(pads) / groups) if pads else 0
    for index, pad in enumerate(pads):
        result[min(index // per_group, groups - 1) if per_group else groups - 1].append(
            pad
        )
    return result
