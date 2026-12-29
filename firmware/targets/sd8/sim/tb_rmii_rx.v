`timescale 1ns/1ps
// Bench of rmii_rx.v with a PHY that is as unhelpful as its data sheet allows: from 3 to 14 ns after the
// clock edge it receives, its outputs are unknown (x). D is the delay of the clock pad, inputs included.
// Every phase is tried with every delay: which ones receive all the data?
module tb;
    reg clk = 0; always #5 clk = ~clk;
    reg tgl = 0; always @(posedge clk) tgl <= ~tgl;
    reg [1:0] phase = 0; reg [3:0] in = 4'bx;
    wire [3:0] q; wire en;
    rmii_rx dut (.clk(clk), .tgl(tgl), .phase(phase), .in(in), .q(q), .en(en));
    real D; integer errors = 0, k, ph, d10, bad, n, first[0:3], last[0:3];
    // PHY: a counter. Transport delays (<=), so that a change may come after the next clock edge.
    reg [3:0] v = 0;
    always @(posedge clk) if (!tgl) begin
        v = v + 1'b1;
        in <= #(D + 3.0) 4'bx;
        in <= #(D + 14.0) v;
    end
    reg [3:0] prev = 0;
    always @(negedge clk) if (en) begin              // q and en are stable half a cycle after the edge
        n = n + 1;
        if (n > 6 && (^q === 1'bx || q !== prev + 4'd1)) bad = bad + 1;
        prev = q;
    end
    initial begin
        for (ph = 0; ph < 4; ph = ph + 1) begin
            phase = ph; first[ph] = -1; last[ph] = -1;
            $write("phase %0d : ", ph);
            for (d10 = 0; d10 < 200; d10 = d10 + 5) begin
                D = d10 / 10.0 + 0.01; #200 bad = 0; n = 0; #2000;
                if (bad != 0) $write("x"); else $write(".");
                if (bad == 0 && first[ph] < 0) first[ph] = d10;
                if (bad == 0) last[ph] = d10;
            end
            $display("  (D de 0 a 19,5 ns par 0,5)");
        end
        // phase 1 (5 ns): safe when 5 + 20 k is in [D + 14, D + 23], so D from 2 to 11
        if (first[1] != 20 || last[1] != 105) begin errors = 1; $display("FAUX : phase 1, %0d a %0d", first[1], last[1]); end
        // phase 3 (15 ns), used until 2026-12-28: only from 12 ns, the slowest end of the real delays
        if (first[3] < 120 && first[3] != 0) begin errors = 1; $display("FAUX : phase 3, %0d", first[3]); end
        if (errors) $display("ECHEC"); else $display("OK");
        $finish;
    end
endmodule
