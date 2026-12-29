// Écoute d'une ligne série (8N1, 38 400 bauds par défaut) et journal des N premiers octets.
// Une ligne qui n'est pas une sortie série (flottante, à 0) ne produit que des erreurs de
// trame, comptées dans `ferr`, et rien dans le journal.
module uart_log #(parameter DIV = 417, parameter AW = 8)(
    input clk, input rx,
    output reg [AW:0] ptr = 0, output reg [7:0] ferr = 0,
    input [AW-1:0] ra, output [7:0] rd,
    output stb, output [7:0] d);         // chaque octet reçu, journal plein ou non

    reg [7:0] mem [0:(1<<AW)-1];
    integer q;
    initial for (q = 0; q < (1<<AW); q = q + 1) mem[q] = 0;
    assign rd = mem[ra];

    reg [2:0] s = 3'b111;
    always @(posedge clk) s <= {s[1:0], rx};
    wire r = s[2];

    reg [9:0] t = 0;
    reg [3:0] n = 0;            // 0 : attente ; 1 : bit de départ ; 2 à 9 : données ; 10 : arrêt
    reg [7:0] sh = 0;
    reg idle = 0;               // la ligne est repassée à 1 depuis le dernier octet
    reg we = 0;
    assign stb = we;
    assign d = sh;
    always @(posedge clk) begin
        we <= 0;
        if (n == 0) begin
            if (r) idle <= 1;
            else if (idle) begin n <= 1; t <= DIV / 2; idle <= 0; end
        end else if (t != 0) t <= t - 1'b1;
        else begin
            t <= DIV - 1;
            if (n == 1) begin if (r) n <= 0; else n <= 2; end          // faux départ
            else if (n <= 9) begin sh <= {r, sh[7:1]}; n <= n + 1'b1; end
            else begin
                n <= 0;
                if (r) we <= 1; else if (ferr != 8'hFF) ferr <= ferr + 1'b1;
            end
        end
        if (we && !ptr[AW]) begin mem[ptr[AW-1:0]] <= sh; ptr <= ptr + 1'b1; end
    end
endmodule
