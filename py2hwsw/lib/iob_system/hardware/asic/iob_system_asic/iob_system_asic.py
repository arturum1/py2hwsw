# SPDX-FileCopyrightText: 2026 IObundle
#
# SPDX-License-Identifier: GPL-3.0-only

import copy


def setup(py_params_dict):
    """ASIC top wrapper for iob_system (two-stage flow).

    This wrapper instantiates iob_system DIRECTLY (not through iob_memwrapper)
    with expose_memory_ports=1, so all memory interfaces are exposed as ports.
    Stage 2 will connect these ports to OpenRAM macros.
    """
    # Get the issuer's ports (which is iob_system with expose_memory_ports=1)
    issuer = py_params_dict.get("issuer", {})
    ports = copy.deepcopy(issuer.get("ports", []))
    connect = {port["name"]: port["name"] for port in ports}

    attributes_dict = {
        "name": py_params_dict["iob_system_params"]["name"] + "_asic",
        "generate_hw": True,
        "ports": ports,
        "subblocks": [
            {
                "core": "iob_system",
                "instance_name": "u_iob_system",
                "instance_description": "iob_system with exposed memory interfaces",
                "connect": connect,
            },
        ],
    }

    return attributes_dict
