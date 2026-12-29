`timescale 1ns/1ps
// Banc d'essai du processeur : exécute le programme chargé (fw.hex du dossier
// courant) et affiche ce qu'il écrit sur la console. S'arrête sur un retour à la ligne.
module tb_cpu;
    reg clk = 0; always #31.25 clk = ~clk;
    reg resetn = 0;
    wire trap; wire [127:0] dbg; wire [15:0] cc; wire [7:0] crd;
    soc dut (.clk(clk), .resetn(resetn), .trap(trap),
             .rx_avail(1'b0), .rx_len(11'd0), .rx_ts(32'd0), .rx_data(32'd0), .tx_busy(1'b0),
             .link(2'b00), .counters(32'd0), .mcu_r0e(32'd0), .dbg(dbg),
             .con_count(cc), .con_ra(10'd0), .con_rd(crd));
    always @(posedge clk) if (dut.con_we) begin
        $write("%c", dut.mem_wdata[7:0]);
        if (dut.mem_wdata[7:0] == 8'h0A) $finish;
    end
    always @(posedge clk) if (trap) begin $display("ARRET du processeur, pc=%h ir=%h", dut.cpu.pc, dut.cpu.ir); $finish; end
    initial begin #500 resetn = 1; #2000000000; $display("TEMPS DEPASSE"); $finish; end
endmodule
