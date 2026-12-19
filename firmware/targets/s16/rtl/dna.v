// Lecture du Device DNA du XC3S1400A (57 bits, primitive DNA_PORT), une fois au démarrage.
//
// DNA_PORT : READ à 1 sur un front montant de CLK charge le registre à décalage, DOUT présente
// alors le bit 56 ; ensuite SHIFT à 1 décale d'un bit par front montant. On cadence CLK à
// clk / 16 (1 MHz à 16 MHz), bien en dessous de la limite de la primitive, et on échantillonne
// DOUT juste avant chaque front montant. Le premier bit lu (bit 56) finit en poids fort de `dna`.
// Durée : 58 périodes, environ 60 µs. Pas de bloc RAM.
//
// Simulation (SIM) : un modèle de DNA_PORT rend SIM_DNA ; SIM_ABSENT = 1 laisse `done` à 0 pour
// toujours (essai du cas « DNA illisible » du firmware).
module dna_read #(parameter [56:0] SIM_DNA = 57'h0, parameter SIM_ABSENT = 0)(
    input clk, output reg [56:0] dna = 0, output reg done = 0);

    reg [3:0] ph = 0;                    // phase dans une période de CLK
    reg [5:0] n = 0;                     // bits lus
    reg started = 0, dclk = 0, rd = 0, sh = 0;
    wire dout;

`ifdef SIM
    reg [56:0] m = 0;
    always @(posedge dclk) if (rd) m <= SIM_DNA; else if (sh) m <= {m[55:0], 1'b0};
    assign dout = m[56];
`else
    DNA_PORT dp (.CLK(dclk), .READ(rd), .SHIFT(sh), .DIN(1'b0), .DOUT(dout));
`endif

    always @(posedge clk) if (!done) begin
        ph <= ph + 1'b1;
        if (ph == 4'd0) dclk <= 0;
        if (ph == 4'd2) begin rd <= !started; sh <= started; end
        if (ph == 4'd7 && started) begin
            dna <= {dna[55:0], dout};
            n <= n + 1'b1;
            if (n == 6'd56 && !SIM_ABSENT) begin done <= 1; sh <= 0; end
        end
        if (ph == 4'd8) begin dclk <= 1; started <= 1; end
    end
endmodule
