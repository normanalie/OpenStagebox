// Réception Ethernet RMII vers une file de 2^LG trames lue par le processeur, chacune dans une
// case de 2^LW mots de 32 bits (LW = 9 : 2 Ko, toute trame Ethernet ; LW = 8 : 1 Ko, trames de
// 1016 octets au plus hors FCS, les plus longues étant perdues et comptées dans n_lost).
//
// Côté RMII (clk = 100 MHz, `en` une fois par période de 20 ns à l'instant d'échantillonnage) :
// vérifie le CRC, ne garde que les trames SoundGrid de contrôle qui nous sont adressées :
//  - destination = diffusion ou notre adresse `mac` (octet 0 = premier octet sur le fil) ;
//  - EtherType 0x8908, nu ou sous étiquette 802.1Q ;
//  - opcode SoundGrid différent de 0 (l'opcode 0 est l'audio, qui ne doit pas noyer le processeur).
// La trame entière (en-tête Ethernet compris, FCS exclu) est rangée par mots de 32 bits, premier
// octet dans l'octet de poids faible. Une trame qui arrive file pleine ou qui dépasse sa case est
// perdue et comptée.
//
// Côté processeur (cclk) : `avail` indique qu'une trame attend ; `len` sa longueur en octets,
// `ts` la valeur de `st` (compteur d'échantillons) à son arrivée ; lecture des mots par
// `raddr` (donnée au cycle suivant) ; `pop` passe à la trame suivante.
module eth_rxq #(parameter LG = 4,      // file de 2^LG trames
                 parameter LW = 9)(     // cases de 2^LW mots
    input clk, input en, input dv, input [1:0] d, input [47:0] mac,
    output reg [15:0] n_good = 0, output reg [15:0] n_bad = 0, output reg [15:0] n_lost = 0,
    input cclk, input [31:0] st,
    output avail, output [10:0] len, output [31:0] ts,
    input [8:0] raddr, output reg [31:0] rdata = 0, input pop);

    localparam IDLE = 0, PRE = 1, DATA = 2, DROP = 3;
    localparam RESIDUE = 32'hDEBB20E3;   // CRC-32 Ethernet (forme réfléchie) après données + FCS

    function [31:0] crc2b(input [31:0] c, input [1:0] b);
        reg [31:0] x;
        begin
            x = c;
            x = (x >> 1) ^ ((x[0] ^ b[0]) ? 32'hEDB88320 : 32'h0);
            x = (x >> 1) ^ ((x[0] ^ b[1]) ? 32'hEDB88320 : 32'h0);
            crc2b = x;
        end
    endfunction

    localparam N = 1 << LG;
    localparam W = 1 << LW;
    reg [31:0] mem [0:W*N-1];            // N cases de 4W octets
    integer q;
    initial for (q = 0; q < W * N; q = q + 1) mem[q] = 0;

    function [LG:0] g2b(input [LG:0] g);     // code de Gray vers binaire
        integer k;
        begin
            g2b[LG] = g[LG];
            for (k = LG - 1; k >= 0; k = k - 1) g2b[k] = g2b[k+1] ^ g[k];
        end
    endfunction

    // ---------------------------------------------------------------- côté RMII
    reg [LG:0] wp = 0;                   // trames rangées (modulo 2N)
    reg [LG:0] wpg = 0;                   // idem en code de Gray, pour l'autre domaine
    reg [LG:0] rpb = 0, rpg = 0;         // trames lues, côté processeur (binaire et Gray)
    reg [LG:0] rg1 = 0, rg2 = 0;         // pointeur de lecture (Gray) resynchronisé
    wire [LG:0] rp = g2b(rg2);
    wire [LG:0] used = wp - rp;
    wire full = used[LG];
    reg [10:0] lens [0:N-1];
    initial for (q = 0; q < N; q = q + 1) lens[q] = 0;

    reg [1:0] s = IDLE;
    reg [31:0] crc = 0, crc1 = 0;
    reg [13:0] n = 0;                    // dibits reçus depuis le SFD
    reg dv1 = 0;
    reg [5:0] bsh = 0;
    reg [23:0] wsh = 0;
    reg ok_dst_b = 0, ok_dst_m = 0, et_plain = 0, tagged = 0, et_tag = 0, op_ok = 0, over = 0, room = 0;
    wire [7:0] bv = {d, bsh};            // octet complet quand n[1:0] == 3
    wire [11:0] bi = n[13:2];            // son rang dans la trame
    reg we = 0; reg [LG+LW-1:0] wa = 0; reg [31:0] wd = 0;
    wire [47:0] macsh = mac >> {bi[2:0], 3'b000};
    // nombre d'octets reçus, FCS compris, connu en fin de trame : (n - 1) / 4
    wire [13:0] nm1 = n - 1'b1;
    wire [11:0] total = nm1[13:2];
    wire accept = crc1 == RESIDUE && n[1:0] == 2'b01 && total >= 64 && !over && room &&
                  (ok_dst_b || ok_dst_m) && ((et_plain || (tagged && et_tag)) && op_ok);

    always @(posedge clk) begin
        rg1 <= rpg; rg2 <= rg1;
        we <= 0;
        if (we) mem[wa] <= wd;
        if (en) case (s)
            IDLE: if (dv && d == 2'b01) s <= PRE;
            PRE:
                if (!dv) s <= IDLE;
                else if (d == 2'b11) begin
                    s <= DATA; crc <= 32'hFFFFFFFF; crc1 <= 32'hFFFFFFFF; n <= 0; dv1 <= 1;
                    ok_dst_b <= 1; ok_dst_m <= 1; et_plain <= 0; tagged <= 0; et_tag <= 0;
                    op_ok <= 0; over <= 0; room <= !full;
                end else if (d != 2'b01) s <= DROP;
            DATA: begin
                crc <= crc2b(crc, d);
                crc1 <= crc;
                if (n != 14'h3FFF) n <= n + 1'b1;
                dv1 <= dv;
                bsh <= {d, bsh[5:2]};
                if (n[1:0] == 2'b11) begin               // un octet de plus
                    if (bi < 6) begin
                        if (bv != 8'hFF) ok_dst_b <= 0;
                        if (bv != macsh[7:0]) ok_dst_m <= 0;
                    end
                    if (bi == 12) begin et_plain <= bv == 8'h89; tagged <= bv == 8'h81; end
                    if (bi == 13) begin if (bv != 8'h08) et_plain <= 0; if (bv != 8'h00) tagged <= 0; end
                    if (bi == 16) et_tag <= bv == 8'h89;
                    if (bi == 17 && bv != 8'h08) et_tag <= 0;
                    if (bi == 24 && et_plain) op_ok <= bv != 0;
                    if (bi == 28 && tagged) op_ok <= bv != 0;
                    if (bi >= 4 * W - 4) over <= 1;    // FCS compris, la case déborderait
                    wsh <= {bv, wsh[23:8]};
                    if (bi[1:0] == 2'b11 && !over && room) begin
                        we <= 1; wa <= {wp[LG-1:0], bi[LW+1:2]}; wd <= {bv, wsh};
                    end
                end
                // CRS_DV peut osciller en fin de trame : la trame est finie après deux dibits à 0.
                // Les données réelles sont alors les dibits 0 à n-2, dont le CRC est dans crc1.
                if (!dv && !dv1) begin
                    s <= IDLE;
                    // Les 4 octets du FCS forment toujours le dernier mot ou sont à cheval :
                    // les octets utiles restants (au plus 3) tiennent dans un mot déjà écrit
                    // ou dans le mot en cours, qui ne contient alors que du FCS ; rien à vider.
                    if (accept) begin
                        lens[wp[LG-1:0]] <= total[10:0] - 11'd4;
                        wp <= wp + 1'b1;
                        wpg <= (wp + 1'b1) ^ ((wp + 1'b1) >> 1);
                        n_good <= n_good + 1'b1;
                    end else if (crc1 == RESIDUE && n[1:0] == 2'b01 && (ok_dst_b || ok_dst_m) &&
                                 (et_plain || (tagged && et_tag)) && op_ok) n_lost <= n_lost + 1'b1;
                    else if (crc1 != RESIDUE) n_bad <= n_bad + 1'b1;
                end
            end
            DROP: if (!dv) s <= IDLE;
        endcase
    end

    // ---------------------------------------------------------------- côté processeur
    reg [LG:0] wg1 = 0, wg2 = 0;
    wire [LG:0] wpc = g2b(wg2);
    reg [LG:0] wpc1 = 0;                 // trames déjà datées
    reg [31:0] tss [0:N-1];
    initial for (q = 0; q < N; q = q + 1) tss[q] = 0;
    assign avail = wpc1 != rpb;          // une trame n'est visible qu'une fois datée
    assign len = lens[rpb[LG-1:0]];
    assign ts = tss[rpb[LG-1:0]];
    always @(posedge cclk) begin
        wg1 <= wpg; wg2 <= wg1;
        // date d'arrivée : une trame par cycle, même si plusieurs sont arrivées d'un coup
        if (wpc != wpc1) begin tss[wpc1[LG-1:0]] <= st; wpc1 <= wpc1 + 1'b1; end
        if (pop && avail) begin rpb <= rpb + 1'b1; rpg <= (rpb + 1'b1) ^ ((rpb + 1'b1) >> 1); end
        rdata <= mem[{rpb[LG-1:0], raddr[LW-1:0]}];
    end
endmodule
