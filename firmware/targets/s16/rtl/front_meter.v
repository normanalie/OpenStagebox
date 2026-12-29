// VU-mètre de façade du S16 : une barre de 8 LED derrière un 74HC595 relié au FPGA par trois
// billes (données A4, horloge B4, verrou A3). Le MCU d'origine ne lit aucun niveau : c'est à la
// gateware de remplir ce registre.
//
// Toutes les PERIOD cycles (1 ms à 16 MHz), et seulement alors : verrou à 0, 8 bits poids fort
// d'abord (le premier bit sorti finit en Q7), donnée changée quand l'horloge descend, horloge à
// 1 MHz (HALF cycles par demi-période), puis verrou à 1 : son front montant recopie le registre
// sur les sorties Q. Au repos : horloge à 0, verrou à 1.
//
// `pattern` est écrit par le firmware en logique « 1 = LED allumée », bit k = sortie Qk du 595
// (Q0 = CLIP, Q7 = SIG d'après le schéma de la façade). La polarité réelle des LED n'est pas
// était pas connue (le schéma se contredit) ; sur le S16, le 2026-12-19, les LED s'allument sur un 1
// (motif CLIP seul vu inversé avec INVERT = 1) : INVERT = 0 par défaut. `ctl`, écrit par JTAG, permet de tout régler sans recompiler :
//   bits 7:0  motif forcé (même logique que `pattern`), pris à la place de `pattern` si bit 8 ;
//   bit 8     forçage du motif ;
//   bit 9     polarité inversée par rapport à INVERT ;
//   bit 10    ordre des bits inversé (Q0 <-> Q7).
module front_meter #(
    parameter PERIOD = 16000,            // cycles entre deux envois (1 ms à 16 MHz)
    parameter HALF = 8,                  // cycles par demi-période de l'horloge (1 MHz à 16 MHz)
    parameter INVERT = 0)(               // 0 : LED allumée par un 1 sur sa sortie Q (relevé sur carte)
    input clk,
    input [7:0] pattern,
    input [10:0] ctl,
    output reg sdo = 1'b0,
    output reg sck = 1'b0,
    output reg cs = 1'b1);

    localparam BIT = 2 * HALF;
    localparam START = BIT;              // premier bit : un temps de bit après la descente du verrou
    localparam LAST = START + 8 * BIT;   // fin du huitième bit
    localparam CW = 14;                  // PERIOD <= 16384 ; HALF : puissance de 2

    wire [7:0] src = ctl[8] ? ctl[7:0] : pattern;
    wire [7:0] ord = ctl[10] ? {src[0], src[1], src[2], src[3], src[4], src[5], src[6], src[7]} : src;
    wire [7:0] lvl = ord ^ {8{(INVERT != 0) ^ ctl[9]}};

    reg [CW-1:0] c = 0;
    reg [7:0] sh = 0;
    // position dans le temps de bit en cours
    wire [CW-1:0] ph = (c - START) & (BIT - 1);

    always @(posedge clk) begin
        c <= (c == PERIOD - 1) ? {CW{1'b0}} : c + 1'b1;
        if (c == 0) begin
            sh <= lvl; cs <= 1'b0;
        end else if (c >= START && c < LAST) begin
            if (ph == 0) begin sck <= 1'b0; sdo <= sh[7]; sh <= {sh[6:0], 1'b0}; end
            else if (ph == HALF) sck <= 1'b1;
        end else if (c == LAST) begin
            sck <= 1'b0;
        end else if (c == LAST + HALF) begin
            cs <= 1'b1;
        end
    end
endmodule
