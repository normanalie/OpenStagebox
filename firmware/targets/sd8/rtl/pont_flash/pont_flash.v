// Pont JTAG -> SPI en lecture seule vers la flash de configuration IC8 (AT45DB081E).
//
// Gateware autonome, chargée par JTAG dans la SRAM du FPGA (rien n'est écrit en flash). Elle ne
// contient que ce pont : aucune autre sortie n'est pilotée (billes inutilisées en pull-down).
//
// Câblage (docs/hardware/behringer/sd8/fpga-pinout.md) : la flash est sur le bus du MCU.
//   R14 SPI_CLK  = SCK de la flash  = MCU PA5
//   P10 SPI_MOSI = SI de la flash   = MCU PA7
//   T14 SPI_MISO = SO de la flash   = MCU PA6 (entrée seule ici)
//   T2  CSO_B    = /CS de la flash  = MCU PA0
// En marche normale le MCU pilote PA5 et PA7 : le pont ne doit rien piloter dans ce cas. Il ne
// pilote que si (1) l'instruction USER1 est chargée et (2) le bus est resté sans aucun front sur
// R14, P10 et T2 pendant plus d'une seconde (mesuré à 16 MHz sur T8, tant que le pont ne pilote
// pas). C'est le cas quand le MCU a abandonné la configuration du FPGA (DONE absent pendant ses
// deux essais) : il reste alors en clignotement d'erreur, PA0, PA5, PA6 et PA7 en entrées.
//
// Protocole, chaîne USER1 (bit 0 de chaque scan sorti en premier) :
//   - les 8 premiers bits de TDI sont l'opcode (poids fort en premier). La flash n'est ni
//     sélectionnée ni cadencée pendant ces 8 bits ;
//   - si l'opcode est dans la liste blanche (lectures seules), /CS descend et la flash reçoit
//     TDI retardé de 8 bits, une horloge SCK par TCK, jusqu'à la sortie de Shift-DR ;
//     sinon la flash n'est jamais sélectionnée pendant tout le scan ;
//   - le bit de données m (après H bits de commande, opcode compris) se lit au bit H + 9 + m de
//     TDO (voir tools/diagnostics/sd8_flash_bridge.py) ;
//   - tant que la flash n'est pas sélectionnée, TDO rend la signature SIG (32 bits).
// Chaîne USER2 (32 bits, lecture seule) : état du pont, voir plus bas.
//
// Liste blanche AT45DB081E : 0x9F identifiant, 0xD7 état, 0x03 et 0x0B lecture continue,
// 0xD2 lecture d'une page, 0x77 registre de sécurité. Tout le reste (écriture, effacement,
// configuration de la taille de page 0x3D..., mise en veille) est refusé par le matériel.
module pont_flash_coeur #(
    parameter [31:0] SIG = 32'h464C5331,  // « FLS1 »
    parameter CALME_BITS = 24             // 2^24 / 16 MHz = 1,05 s de bus calme
) (
    // Côté JTAG (BSCAN_SPARTAN3A)
    input  wire tck,
    input  wire tdi,
    input  wire sel1,
    input  wire sel2,
    input  wire shift,
    input  wire capture,
    output wire tdo1,
    output wire tdo2,
    // Horloge 16 MHz (T8), pour la surveillance du bus
    input  wire clk16,
    // Côté flash : valeurs et validation des sorties
    output wire sck_o,
    output wire si_o,
    output wire cs_n_o,
    output wire oe,
    input  wire sck_i,
    input  wire si_i,
    input  wire so_i,
    input  wire cs_n_i
);
    // ---- Surveillance du bus (domaine 16 MHz) ----
    reg [2:0] s1 = 3'b111, s2 = 3'b111, s3 = 3'b111;   // R14, P10, T2 synchronisés
    reg [CALME_BITS-1:0] calme_cpt = 0;
    reg calme = 0;
    reg [15:0] fronts = 0;                              // fronts vus depuis le chargement
    reg [2:0] sel_s = 0;                                // USER1 chargée, synchronisé
    reg oe_r = 0;
    always @(posedge clk16) begin
        s1 <= {cs_n_i, si_i, sck_i};
        s2 <= s1;
        s3 <= s2;
        sel_s <= {sel_s[1:0], sel1};
        // Validation des sorties un cycle au moins après le gel de la surveillance : les fronts
        // que fait le pont lui-même (dont le passage de l'état flottant à piloté) ne comptent pas.
        oe_r <= sel_s[2] & calme;
        if (sel_s[1] || oe_r) begin
            // USER1 chargée ou pont en train de piloter : surveillance gelée.
        end else if (s3 != s2) begin
            calme_cpt <= 0;
            calme <= 1'b0;
            if (fronts != 16'hFFFF) fronts <= fronts + 1'b1;
        end else if (!calme) begin
            calme_cpt <= calme_cpt + 1'b1;
            if (&calme_cpt) calme <= 1'b1;
        end
    end
    // Le pont pilote tant que USER1 est chargée et que le bus était calme au moment où elle l'a
    // été. Après USER1, les sorties relâchées vers les pull-up peuvent faire un front : il faut
    // alors une nouvelle seconde de calme.
    assign oe = oe_r;

    // ---- Pont (domaine TCK) ----
    wire sh = sel1 & shift;
    reg [7:0] sr = 0;          // 8 derniers bits de TDI ; sr[7] = le plus ancien
    reg [3:0] cnt = 0;         // bits décalés depuis Capture-DR, saturé à 9
    reg [31:0] sig = 0;
    reg miso_r = 1'b1;
    reg en = 0;                // flash sélectionnée et cadencée (change sur front descendant)
    reg si_r = 0;
    reg [7:0] refus = 0;       // opcodes refusés (compteur saturé), pour USER2

    function ok_op(input [7:0] op);
        ok_op = (op == 8'h9F) || (op == 8'hD7) || (op == 8'h03) || (op == 8'h0B) ||
                (op == 8'hD2) || (op == 8'h77);
    endfunction

    always @(posedge tck) begin
        miso_r <= so_i;
        if (sel1 && capture) begin
            cnt <= 0;
            sig <= SIG;
        end else if (sh) begin
            sr <= {sr[6:0], tdi};
            sig <= {1'b0, sig[31:1]};
            if (cnt != 4'd9) cnt <= cnt + 1'b1;
        end
    end

    always @(negedge tck) begin
        si_r <= sr[7];
        if (!sh)
            en <= 1'b0;
        else if (cnt == 4'd8 && !en) begin
            if (ok_op(sr) && oe) en <= 1'b1;
            else if (refus != 8'hFF) refus <= refus + 1'b1;
        end
    end

    assign sck_o = tck & en;
    assign si_o = si_r;
    assign cs_n_o = ~en;
    assign tdo1 = en ? miso_r : sig[0];

    // ---- USER2 : état, 32 bits, bit 0 en premier ----
    //  [7:0]   0xA5 (repère)
    //  [8]     calme  [9] oe  [10] R14  [11] P10  [12] T14  [13] T2 (niveaux synchronisés)
    //  [15:14] 0
    //  [23:16] opcodes refusés
    //  [31:24] fronts vus sur le bus (8 bits de poids faible, saturé)
    reg [31:0] st = 0;
    always @(posedge tck) begin
        if (sel2 && capture)
            st <= {fronts == 16'hFFFF ? 8'hFF : fronts[7:0], refus, 2'b00,
                   s3[2], so_i, s3[1], s3[0], oe, calme, 8'hA5};
        else if (sel2 && shift)
            st <= {1'b0, st[31:1]};
    end
    assign tdo2 = st[0];
endmodule

`ifndef SIM
module pont_flash (
    input  wire clk16,      // T8
    inout  wire spi_clk,    // R14
    inout  wire spi_mosi,   // P10
    input  wire spi_miso,   // T14
    inout  wire cso_b       // T2
);
    wire tck, tdi, sel1, sel2, shift, capture, tdo1, tdo2;
    wire drck1, drck2, rst, upd, tms;
    BSCAN_SPARTAN3A bs (.CAPTURE(capture), .DRCK1(drck1), .DRCK2(drck2), .RESET(rst),
                        .SEL1(sel1), .SEL2(sel2), .SHIFT(shift), .TCK(tck), .TDI(tdi),
                        .TMS(tms), .UPDATE(upd), .TDO1(tdo1), .TDO2(tdo2));
    wire sck_o, si_o, cs_n_o, oe;
    pont_flash_coeur c (.tck(tck), .tdi(tdi), .sel1(sel1), .sel2(sel2), .shift(shift),
                        .capture(capture), .tdo1(tdo1), .tdo2(tdo2), .clk16(clk16),
                        .sck_o(sck_o), .si_o(si_o), .cs_n_o(cs_n_o), .oe(oe),
                        .sck_i(spi_clk), .si_i(spi_mosi), .so_i(spi_miso), .cs_n_i(cso_b));
    assign spi_clk  = oe ? sck_o  : 1'bz;
    assign spi_mosi = oe ? si_o   : 1'bz;
    assign cso_b    = oe ? cs_n_o : 1'bz;
endmodule
`endif
