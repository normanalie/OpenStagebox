// Lecture cyclique, par MDIO, de 8 registres des PHY d'adresse 0 et 1. Aucune écriture.
// regs[16*(8*phy + i) +: 16] = registre numéro {0,1,2,3,4,5,18,31}[i] du PHY `phy`.
module mdio_poll(
    input clk, output reg mdc = 0, output reg mdo = 1, output reg mdoe = 0, input mdi,
    output [255:0] regs, output reg [7:0] rounds = 0);

    reg [15:0] r [0:15];
    integer q;
    initial for (q = 0; q < 16; q = q + 1) r[q] = 0;
    genvar g;
    generate for (g = 0; g < 16; g = g + 1) begin : flat
        assign regs[16*g +: 16] = r[g];
    end endgenerate

    reg [5:0] div = 0;       // MDC = clk / 64
    reg [6:0] bit = 0;       // 0..31 préambule, 32..45 en-tête, 46..47 retournement, 48..63 données
    reg [3:0] idx = 0;       // {phy, sélection du registre}
    reg [15:0] sh = 0;
    reg [4:0] ra;
    always @* case (idx[2:0])
        0: ra = 0; 1: ra = 1; 2: ra = 2; 3: ra = 3; 4: ra = 4; 5: ra = 5; 6: ra = 18; default: ra = 31;
    endcase
    wire [13:0] hdr = {2'b01, 2'b10, 4'b0000, idx[3], ra};   // start, lecture, PHY, registre

    always @(posedge clk) begin
        div <= div + 1'b1;
        if (div == 0) begin              // front descendant : la sortie change
            mdc <= 0;
            if (bit < 32) begin mdo <= 1; mdoe <= 1; end
            else if (bit < 46) begin mdo <= hdr[45 - bit]; mdoe <= 1; end
            else mdoe <= 0;
        end
        if (div == 32) begin             // front montant : le PHY a posé ce bit après le front précédent
            mdc <= 1;
            if (bit >= 48 && bit < 64) sh <= {sh[14:0], mdi};
        end
        if (div == 60) begin
            if (bit == 64) begin
                r[idx] <= sh;
                idx <= idx + 1'b1;
                if (idx == 15) rounds <= rounds + 1'b1;
            end
            bit <= (bit == 71) ? 7'd0 : bit + 1'b1;
        end
    end
endmodule
