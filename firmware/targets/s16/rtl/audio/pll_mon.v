// Contrôle de la PLL audio : la sortie de la PLL (512 fois le word clock) est divisée par 512
// dans son propre domaine, puis comparée au word clock dans le domaine 16 MHz.
//
//  - hz : fronts de (sortie / 512) comptés sur une porte de GATE cycles (1 s sur la carte),
//    donc la fréquence d'échantillonnage restituée, en Hz ;
//  - diff : fronts restitués moins fronts du word clock, modulo 256. Constant = PLL verrouillée ;
//  - seq : numéro de la mesure, qui n'avance que si le 16 MHz tourne (toujours) : c'est `hz`
//    à zéro qui signale une PLL muette.
module pll_mon #(parameter GATE = 16000000)(
    input clk, input pll_out, input wclk,
    output [31:0] mon);

    reg [8:0] div = 0;
    always @(posedge pll_out) div <= div + 1'b1;

    reg [2:0] s = 0, r = 0;
    always @(posedge clk) begin s <= {s[1:0], div[8]}; r <= {r[1:0], wclk}; end
    wire se = s[1] & ~s[2], re = r[1] & ~r[2];

    reg [23:0] gate = 0;
    reg [17:0] cnt = 0, hz = 0;
    reg [7:0] diff = 0;
    reg [5:0] seq = 0;
    always @(posedge clk) begin
        if (gate == GATE - 1) begin gate <= 0; hz <= cnt + se; cnt <= 0; seq <= seq + 1'b1; end
        else begin gate <= gate + 1'b1; if (se) cnt <= cnt + 1'b1; end
        if (se & ~re) diff <= diff + 1'b1;
        if (re & ~se) diff <= diff - 1'b1;
    end
    assign mon = {seq, diff, hz};
endmodule
