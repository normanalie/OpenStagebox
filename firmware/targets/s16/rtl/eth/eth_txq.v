// Émission Ethernet RMII d'une trame préparée par le processeur.
//
// Côté processeur (cclk) : écrire la trame (en-tête Ethernet compris, sans FCS) par mots de
// 32 bits, premier octet dans l'octet de poids faible, puis donner sa longueur avec `send`.
// `busy` reste à 1 jusqu'à la fin de l'émission. Les trames trop courtes sont complétées par
// des zéros jusqu'à 60 octets ; le FCS est ajouté.
//
// Horodatage au départ : si `stamp[9]` vaut 1 à la demande, le mot de 32 bits d'indice
// `stamp[8:0]` de la trame est remplacé par le compteur du maître (`mt`, recopié du domaine c16 à
// chaque bascule de `mtt`) relevé au début du préambule : mot 0 d'une balise, t3 d'une réponse de
// synchronisation. Le firmware ne peut pas le faire : la trame attend parfois derrière l'audio.
//
// Côté RMII (clk = 100 MHz, `en` une fois par période de 20 ns) : les sorties changent quand
// `en` vaut 1, soit sur le front descendant de l'horloge RMII fournie au PHY.
module eth_txq(
    input cclk, input we, input [8:0] waddr, input [31:0] wdata,
    input send, input [10:0] len, input [9:0] stamp, output busy,
    input [31:0] mt, input mtt,
    input clk, input en,
    input hold, output idle,             // l'émission audio passe d'abord ; libre = ni trame ni silence en cours
    output reg txen = 0, output reg [1:0] txd = 0, output reg [15:0] n_sent = 0);

    function [31:0] crc2b(input [31:0] c, input [1:0] b);
        reg [31:0] x;
        begin
            x = c;
            x = (x >> 1) ^ ((x[0] ^ b[0]) ? 32'hEDB88320 : 32'h0);
            x = (x >> 1) ^ ((x[0] ^ b[1]) ? 32'hEDB88320 : 32'h0);
            crc2b = x;
        end
    endfunction

    reg [31:0] mem [0:511];
    integer q;
    initial for (q = 0; q < 512; q = q + 1) mem[q] = 0;

    // ---------------------------------------------------------------- côté processeur
    reg req = 0;                         // bascule à chaque demande
    reg ack = 0;                         // bascule à chaque trame partie (côté RMII)
    reg [10:0] lenr = 0;
    reg [9:0] stampr = 0;
    reg [1:0] ack_s = 0;
    assign busy = req != ack_s[1];
    always @(posedge cclk) begin
        if (we) mem[waddr] <= wdata;
        if (send && !busy) begin req <= ~req; lenr <= len; stampr <= stamp; end
        ack_s <= {ack_s[0], ack};
    end

    // ---------------------------------------------------------------- côté RMII
    reg [2:0] req_s = 0;
    reg [13:0] k = 0;                    // dibit en cours
    reg act = 0;
    reg [5:0] gap = 0;
    reg [31:0] crc = 0;
    reg [10:0] lr = 0;                   // longueur fournie
    wire [13:0] kd = k - 14'd32;
    wire [10:0] bidx = kd[12:2];
    reg [31:0] word = 0;
    always @(posedge clk) word <= mem[bidx[10:2]];
    // compteur du maître dans ce domaine, puis relevé au départ de la trame
    reg [2:0] mts = 0; reg [31:0] tnow = 0, tsl = 0; reg [9:0] sr = 0; reg hit = 0;
    always @(posedge clk) begin
        mts <= {mts[1:0], mtt};
        if (mts[2] != mts[1]) tnow <= mt;               // mt est stable depuis au moins un cycle c16
        hit <= sr[9] && bidx[10:2] == sr[8:0];           // aligné sur `word`
    end
    wire [31:0] wv = hit ? tsl : word;
    assign idle = !act && gap == 0;
    wire [7:0] b = (bidx < lr) ? (wv >> {bidx[1:0], 3'b000}) : 8'h00;
    wire [1:0] dd = b >> {kd[1:0], 1'b0};
    // Début et fin du FCS, rangés au départ de la trame d'après Ln, les octets de données bourrage compris : calculés
    // à chaque cycle, l'additionneur et la comparaison qui suit dépassaient 10 ns sur la cible S16.
    wire [10:0] Ln = (lenr < 11'd60) ? 11'd60 : lenr;
    reg [13:0] kf = 0, kf16 = 0;
    wire [13:0] kfo = k - kf;
    wire [31:0] ncrc = ~crc;
    wire [1:0] df = ncrc >> {kfo[3:0], 1'b0};

    always @(posedge clk) begin
        req_s <= {req_s[1:0], req};
        if (en) begin
            if (!act) begin
                txen <= 0; txd <= 0;
                if (gap != 0) gap <= gap - 1'b1;         // silence de 12 octets entre trames
                else if (req_s[2] != ack && !hold) begin
                    act <= 1; k <= 0; crc <= 32'hFFFFFFFF;
                    lr <= lenr;
                    kf <= 14'd32 + {1'b0, Ln, 2'b00}; kf16 <= 14'd48 + {1'b0, Ln, 2'b00};
                    sr <= stampr; tsl <= tnow;
                end
            end else begin
                k <= k + 1'b1;
                txen <= 1;
                if (k < 31) txd <= 2'b01;
                else if (k == 31) txd <= 2'b11;
                else if (k < kf) begin txd <= dd; crc <= crc2b(crc, dd); end
                else if (k < kf16) txd <= df;
                else begin
                    txen <= 0; txd <= 0; act <= 0; gap <= 6'd48;
                    ack <= ~ack; n_sent <= n_sent + 1'b1;
                end
            end
        end
    end
endmodule
