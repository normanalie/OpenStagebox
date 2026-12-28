// RMII inputs: two flip-flops in the I/O block (both edges of the 100 MHz clock), then one of four
// sampling instants. `tgl` toggles at 100 MHz; the RMII clock sent to the PHY rises on the edge where
// `tgl` goes to 1. Instant used, in ns after that edge, inside the FPGA:
//
//   phase   0    1    2    3
//   ns     10    5    0   15
//
// (Before 2026-12-28 the comments said 0, 15, 10, 5: the simulation left out the I/O flip-flops.)
// The PHY may change its outputs from 3 to 14 ns after the clock edge it receives; the delay of both
// pads comes on top. toolchains/xilinx-ise/check_rmii.py computes the margins of each image.
//
// `q` is valid when `en` is 1, one cycle out of two.
module rmii_rx (
    input clk, input tgl, input [1:0] phase,
    input [3:0] in,
    output reg [3:0] q = 0, output reg en = 0);

    wire [3:0] p, n;
    genvar i;
    generate for (i = 0; i < 4; i = i + 1) begin : ddr
        wire q0, q1;
`ifdef SIM
        reg m0 = 0, m1 = 0;
        always @(posedge clk) m0 <= in[i];
        always @(negedge clk) m1 <= in[i];
        assign q0 = m0; assign q1 = m1;
`else
        // No alignment: C0 alignment cannot be placed on these balls.
        IDDR2 #(.DDR_ALIGNMENT("NONE")) d0 (.C0(clk), .C1(~clk), .CE(1'b1), .D(in[i]),
                                           .R(1'b0), .S(1'b0), .Q0(q0), .Q1(q1));
`endif
        reg rp = 0, sn = 0, rn = 0;
        always @(negedge clk) sn <= q1;
        always @(posedge clk) begin rp <= q0; rn <= sn; end
        assign p[i] = rp; assign n[i] = rn;
    end endgenerate

    always @(posedge clk) begin
        q <= phase[0] ? n : p;
        en <= phase[1] ^ tgl;
    end
endmodule
