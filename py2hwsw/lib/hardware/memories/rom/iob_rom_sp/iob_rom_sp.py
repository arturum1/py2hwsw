# SPDX-FileCopyrightText: 2026 IObundle
#
# SPDX-License-Identifier: GPL-3.0-only


def setup(py_params_dict):
    attributes_dict = {
        "generate_hw": True,
        "confs": [
            {
                "name": "HEXFILE",
                "type": "P",
                "val": '"none"',
                "min": "NA",
                "max": "NA",
                "descr": "Name of file to load into RAM",
            },
            {
                "name": "ADDR_W",
                "type": "P",
                "val": "10",
                "min": "0",
                "max": "NA",
                "descr": "Address bus width",
            },
            {
                "name": "DATA_W",
                "type": "P",
                "val": "32",
                "min": "0",
                "max": "NA",
                "descr": "Data bus width",
            },
            {
                "name": "MEM_INIT_FILE_INT",
                "type": "D",
                "val": '{HEXFILE, ".hex"}',
                "min": "NA",
                "max": "NA",
                "descr": "",
            },
            {
                "name": "MEM_ASIC",
                "type": "P",
                "val": "0",
                "min": "0",
                "max": "1",
                "descr": "Use ASIC hard macros (1) or behavioral RTL (0)",
            },
            {
                "name": "MEM_BLACKBOX",
                "type": "P",
                "val": "0",
                "min": "0",
                "max": "1",
                "descr": "Use blackbox (1) or real memory (0)",
            },
        ],
        "ports": [
            {
                "name": "rom_sp_s",
                "descr": "ROM interface",
                "signals": {
                    "type": "rom_sp",
                    "ADDR_W": "ADDR_W",
                    "DATA_W": "DATA_W",
                },
            },
        ],
        "snippets": [
            {
                "verilog_code": """
    generate
        if (MEM_BLACKBOX) begin : g_blackbox
            // Blackbox memory - no internal logic, for ASIC flow without memory macros
            // Outputs are driven to 0 to avoid X-propagation
            assign r_data_o = {DATA_W{1'b0}};
        end else if (MEM_ASIC) begin : g_asic
            rom_1rw_wrapper #(
                .ADDR_WIDTH(ADDR_W),
                .DATA_WIDTH(DATA_W),
                .HEXFILE(MEM_INIT_FILE_INT),
                .SIMULATION(0)
            ) u_rom (
                .clk  (clk_i),
                .en   (en_i),
                .addr (addr_i),
                .dout (r_data_o)
            );
        end else begin : g_behavioral
            localparam INIT_RAM = (MEM_INIT_FILE_INT != "none.hex") ? 1 : 0;
            reg [DATA_W-1:0] rom[(2**ADDR_W)-1:0];
            reg [DATA_W-1:0] r_data_int;
            initial if (INIT_RAM) $readmemh( MEM_INIT_FILE_INT, rom, 0, (2 ** ADDR_W) - 1);
            always @(posedge clk_i) if (en_i) r_data_int <= rom[addr_i];
            assign r_data_o = r_data_int;
        end
    endgenerate
             """,
            },
        ],
    }

    return attributes_dict
