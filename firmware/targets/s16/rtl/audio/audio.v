// Chemin audio SoundGrid, entièrement matériel : le processeur ne fait que le configurer.
//
// Format des paquets (stream.audio, relevé face à LV1 16.5) : en-tête Ethernet, en-tête SoundGrid
// de 22 octets (service 1 vers 1, opcode 0), jeton de configuration (octets 28 à 31 de la trame),
// compteur d'échantillons du premier échantillon (40 à 43), échantillons par paquet (44, 45),
// numéro de flux (46, 47), puis les échantillons en flottant 32 bits petit-boutiste, voie par
// voie. 8, 16 ou 32 échantillons par paquet (FPP), choisis flux par flux par le processeur
// (registre 18) : LV1 les choisit d'après le tampon réseau de son serveur (40 et 56 : 8 ; 80 et 112 :
// 16 ; 160 et 224 : 32) ; le pilote SoundGrid du PC reste à 32, d'où des tailles mêlées.
//
// Réception (domaine clk, 100 MHz) : un paquet qui nous est adressé est retenu si son jeton est
// celui attendu et si (adresse source, numéro de flux, FPP) figure dans la table des 4 flux. Chaque
// échantillon est rangé tel quel dans le tampon de gigue, à l'adresse {sortie, date} : la date
// est le compteur du maître, donc l'ordre et le retard d'arrivée n'importent pas.
// Le CRC n'est pas vérifié avant rangement : une trame corrompue donne un paquet faux.
//
// Lecture (domaine c16) : à chaque échantillon, la sortie c joue la case de date
// (compteur du maître - lat ; lat < 128 - le plus grand FPP reçu). Une sortie qui n'a rien reçu depuis 255 échantillons est muette.
//
// S16 : 16 entrées (deux lignes d'ADC) et 8 sorties. Les voies des flux émis sont codées sur 5 bits
// (0 à 15 : entrée ; 16 : silence) : 4 bits dans les registres 14 à 17, le cinquième dans le
// registre 19. Les flux émis 0 et 1 ont jusqu'à 18 voies (16 entrées et les 2 voies AES de la
// STG-1608, muettes) : voies 8 à 15 dans les registres 20 à 22, voies 16 et 17 dans le registre 23.
// Les flux 2 et 3 restent à 8 voies (au-delà : silence). LV1 remplit un flux jusqu'à 1 500 octets
// (11 voies à 32 échantillons, 22 à 16, 45 à 8) : le processeur refuse ce qui dépasse 18 voies ou
// 1 500 octets, le bloc ne vérifie rien.
//
// Émission : à chaque échantillon les 16 entrées sont converties en flottant et rangées ; toutes
// les 8 dates, chacun des 4 flux d'émission, s'il est actif et si son FPP divise la date suivante,
// part à son tour : 48 octets d'en-tête préparés par le processeur (la date y est insérée), puis
// les voies listées. Un tour qui arrive pendant le précédent attend sa fin (un tour en attente au
// plus). Le tampon d'émission garde les 64 dernières dates de chacune des 16 entrées : la première date
// d'un paquet est réécrite 64 - FPP échantillons après qu'il est prêt (32 au pire, 667 us à
// 48 kHz), alors que 4 paquets de 8 voies et 32 échantillons durent environ 350 us à 100 Mb/s, et
// deux paquets de 1 500 octets (11 voies à 32 échantillons) environ 245 us, plus une trame du
// processeur (125 us au plus).
//
// Les conversions flottant <-> 24 bits se font toutes à 16 MHz, où le temps ne manque pas.
// Écrit pour XST (Spartan-3A) : pas d'écriture à indice variable dans un vecteur, mémoires
// décrites selon les modèles de bloc RAM, contenu initial seulement en simulation.
module audio (
    input c16,
    input tick, input [31:0] st,         // un échantillon ; compteur local
    // registres (processeur)
    input reg_we, input reg_re, input [4:0] reg_a, input [31:0] reg_wd, output reg [31:0] reg_rd = 0,
    // convertisseurs : entrées prises et sorties rendues à chaque tick (24 bits signés par voie)
    input [383:0] adc, output reg [191:0] dac = 0,
    // RMII
    input clk, input rx_en, input rx_dv, input [1:0] rx_d, input [47:0] mac,
    input tx_en, input txq_idle, output reg tx_hold = 0,
    output reg txen = 0, output reg [1:0] txd = 0,
    // compteur du maître pour d'autres domaines : valeur et bascule à chaque changement (c16)
    output reg [31:0] mtx = 0, output reg mtt = 0);


    function [31:0] crc2b(input [31:0] c, input [1:0] b);
        reg [31:0] x;
        begin
            x = c;
            x = (x >> 1) ^ ((x[0] ^ b[0]) ? 32'hEDB88320 : 32'h0);
            x = (x >> 1) ^ ((x[0] ^ b[1]) ? 32'hEDB88320 : 32'h0);
            crc2b = x;
        end
    endfunction

    // Flottant simple précision vers 24 bits signés (1.0 = pleine échelle, saturé).
    function [23:0] f2s(input [31:0] f);
        reg [7:0] e; reg [23:0] m; reg [7:0] sh; reg [23:0] v;
        begin
            e = f[30:23]; m = {1'b1, f[22:0]}; sh = 8'd127 - e;
            if (e >= 8'd127) v = 24'h7FFFFF;
            else if (sh > 8'd23) v = 24'h0;
            else v = m >> sh[4:0];
            f2s = f[31] ? -v : v;
        end
    endfunction

    // 24 bits signés vers flottant (priorité du premier 1 en cascade, sans boucle).
    function [31:0] s2f(input [23:0] s);
        reg [23:0] a; reg [4:0] lz; integer k;
        begin
            a = s[23] ? -s : s;
            lz = 5'd0;
            for (k = 0; k < 24; k = k + 1) if (a[k]) lz = 23 - k;
            a = a << lz;
            s2f = (s == 0) ? 32'h0 : {s[23], 8'd127 - {3'b0, lz}, a[22:0]};
        end
    endfunction

    // ---------------------------------------------------------------- registres
    //  0 E : bit 0 réception, bits 23:8 signal de test sur l'entrée i ; L : paquets reçus et émis
    //  1 E : décalage (compteur du maître = st + décalage)
    //  2 E : [6:0] retard de lecture
    //  3 E : jeton attendu en réception
    //  4 à 7 E : flux reçu i : bit 31 valide, [30:24] numéro de flux, [23:0] fin de l'adresse source
    //  8 à 11 E : flux émis 0 à 3 : bit 4 actif, {bit 5, [3:0]} nombre de voies (0 : en-tête seul,
    //   60 octets ; 1 à 8 : bit 5 à 0, comme avant ; jusqu'à 18 pour les flux 0 et 1)
    // 12 E : carte de réception {flux[1:0], position[3:0], valide, sortie[2:0]}
    // 13 E : octet d'en-tête d'émission {flux[1:0], rang[5:0], octet[7:0]}
    // 14, 15, 16, 17 E : voies des flux émis 0, 1, 2, 3 : 8 x 4 bits, bits 3:0 du code de la voie
    // 19 E : bit 4 du code de chaque voie (1 : silence), 8 bits par flux émis : [7:0] flux 0 ... [31:24] flux 3
    // 20, 21 E : voies 8 à 15 des flux émis 0 et 1 : 8 x 4 bits, bits 3:0 du code
    // 22 E : bit 4 du code des voies 8 à 15 : [7:0] flux 0, [15:8] flux 1
    // 23 E : codes de 5 bits des voies 16 et 17 : [4:0] et [9:5] flux 0, [14:10] et [19:15] flux 1
    // 18 E : échantillons par paquet, 2 bits par flux (0 : 8, 1 : 16, 2 : 32 ; 3 vaut 1) :
    //   [7:0] flux émis 0 à 3, [15:8] flux reçus 0 à 3 ; au départ, 16 partout
    // 16 à 31 L : crêtes des entrées 0 à 15 depuis la dernière lecture ; 8 à 15 L : crêtes des
    //   sorties 0 à 7 ; 0 à 7 L : paquets reçus et émis. L'écriture ne touche pas aux crêtes
    reg [23:0] ctl = 0;
    reg [31:0] off = 0, token = 0;
    reg [6:0] lat = 7'd48;
    reg [7:0] tlg = 8'h55, rlg = 8'h55;  // échantillons par paquet de chaque flux : 8 << lg
    function [1:0] lgv(input [1:0] v); lgv = v == 2'd3 ? 2'd1 : v; endfunction
    function [7:0] fppof(input [1:0] g); fppof = g == 2'd0 ? 8'd8 : g == 2'd1 ? 8'd16 : 8'd32; endfunction
    reg [31:0] rs0 = 0, rs1 = 0, rs2 = 0, rs3 = 0;
    reg [31:0] tcfg0 = 0, tcfg1 = 0, tcfg2 = 0, tcfg3 = 0, tsil = 0;
    reg [31:0] tcfx0 = 0, tcfx1 = 0;     // voies 8 à 15 des flux 0 et 1
    reg [15:0] tsilx = 0; reg [19:0] txx = 0;
    reg [5:0] tctl0 = 0, tctl1 = 0, tctl2 = 0, tctl3 = 0;
    always @(posedge c16) if (reg_we) begin
        case (reg_a)
            5'd0: ctl <= reg_wd[23:0];
            5'd1: off <= reg_wd;
            5'd2: lat <= reg_wd[6:0];
            5'd3: token <= reg_wd;
            5'd4: rs0 <= reg_wd;
            5'd5: rs1 <= reg_wd;
            5'd6: rs2 <= reg_wd;
            5'd7: rs3 <= reg_wd;
            5'd8: tctl0 <= reg_wd[5:0];
            5'd9: tctl1 <= reg_wd[5:0];
            5'd10: tctl2 <= reg_wd[5:0];
            5'd11: tctl3 <= reg_wd[5:0];
            5'd20: tcfx0 <= reg_wd;
            5'd21: tcfx1 <= reg_wd;
            5'd22: tsilx <= reg_wd[15:0];
            5'd23: txx <= reg_wd[19:0];
            5'd14: tcfg0 <= reg_wd;
            5'd15: tcfg1 <= reg_wd;
            5'd16: tcfg2 <= reg_wd;
            5'd17: tcfg3 <= reg_wd;
            5'd19: tsil <= reg_wd;
            5'd18: begin
                tlg <= {lgv(reg_wd[7:6]), lgv(reg_wd[5:4]), lgv(reg_wd[3:2]), lgv(reg_wd[1:0])};
                rlg <= {lgv(reg_wd[15:14]), lgv(reg_wd[13:12]), lgv(reg_wd[11:10]), lgv(reg_wd[9:8])};
            end
            default: ;
        endcase
    end
    // Mémoires de configuration (LUT) : écrites à 16 MHz, lues sans horloge dans le domaine clk.
    // Elles ne changent que pendant une reprogrammation, réception et émission coupées.
    reg [3:0] map [0:63];
    reg [7:0] hdr [0:255];
    integer q;
`ifdef SIM
    initial begin
        for (q = 0; q < 64; q = q + 1) map[q] = 0;
        for (q = 0; q < 256; q = q + 1) hdr[q] = 0;
    end
`endif
    always @(posedge c16) if (reg_we && reg_a == 5'd12) map[reg_wd[9:4]] <= reg_wd[3:0];
    always @(posedge c16) if (reg_we && reg_a == 5'd13) hdr[reg_wd[15:8]] <= reg_wd[7:0];

    // ---------------------------------------------------------------- réception (clk)
    reg [31:0] jb [0:1023];              // tampon de gigue : 8 sorties x 128 dates (bloc RAM)
`ifdef SIM
    initial for (q = 0; q < 1024; q = q + 1) jb[q] = 0;
`endif
    reg [1:0] rs = 0;                    // 0 repos, 1 préambule, 2 données, 3 rejet
    reg [13:0] rn = 0;
    reg [5:0] bsh = 0; reg [23:0] wsh = 0;
    wire [7:0] bv = {rx_d, bsh};
    wire [11:0] bi = rn[13:2];
    wire [47:0] macsh = mac >> {bi[2:0], 3'b000};
    reg rok = 0;
    reg [23:0] src = 0; reg [31:0] tok = 0, rts = 0; reg [15:0] sid = 0; reg [7:0] rfpp = 0;
    reg [1:0] slot = 0, slg = 0; reg hit = 0;
    // FPP attendu de chaque flux reçu : rlg ne change qu'en reprogrammation, réception coupée.
    wire [7:0] rf0 = fppof(rlg[1:0]), rf1 = fppof(rlg[3:2]), rf2 = fppof(rlg[5:4]), rf3 = fppof(rlg[7:6]);
    wire [3:0] hits = {rs3[31] && rs3[23:0] == src && {9'b0, rs3[30:24]} == sid && rfpp == rf3,
                       rs2[31] && rs2[23:0] == src && {9'b0, rs2[30:24]} == sid && rfpp == rf2,
                       rs1[31] && rs1[23:0] == src && {9'b0, rs1[30:24]} == sid && rfpp == rf1,
                       rs0[31] && rs0[23:0] == src && {9'b0, rs0[30:24]} == sid && rfpp == rf0};
    wire [11:0] si = bi - 12'd48;        // rang de l'octet dans les échantillons
    // Rangement en trois temps (le chemin octet -> carte -> adresse ne tient pas en 10 ns) :
    // p1 au dernier octet d'un échantillon, lecture de la carte, puis écriture du tampon.
    reg p1 = 0, p2 = 0; reg [11:0] p1si = 0; reg [31:0] p1d = 0, p2d = 0;
    reg [3:0] mvq = 0; reg [6:0] p2t = 0;
    // Rang de l'octet -> voie du flux et position dans le paquet, selon la taille des paquets.
    wire [3:0] p1ch = slg == 2'd0 ? p1si[8:5] : slg == 2'd1 ? p1si[9:6] : p1si[10:7];
    wire [4:0] p1pos = slg == 2'd0 ? {2'b0, p1si[4:2]} : slg == 2'd1 ? {1'b0, p1si[5:2]} : p1si[6:2];
    wire si_ok = slg == 2'd0 ? si[11:9] == 0 : slg == 2'd1 ? si[11:10] == 0 : !si[11];   // voie < 16
    wire [3:0] mv = map[{slot, p1ch}];
    reg jwe = 0; reg [9:0] jwa = 0; reg [31:0] jwd = 0;
    reg [7:0] fresh = 0;                 // bascule à chaque échantillon rangé pour la sortie
    reg [15:0] n_rx = 0;
    always @(posedge clk) if (jwe) jb[jwa] <= jwd;
    integer qf;
    always @(posedge clk) begin
        jwe <= 0; p1 <= 0; p2 <= p1;
        mvq <= mv; p2d <= p1d; p2t <= rts[6:0] + {2'b0, p1pos};
        if (p2 && mvq[3]) begin jwe <= 1; jwa <= {mvq[2:0], p2t}; jwd <= p2d; end
        if (jwe) for (qf = 0; qf < 8; qf = qf + 1) if (jwa[9:7] == qf) fresh[qf] <= ~fresh[qf];
        if (rx_en) case (rs)
            2'd0: if (rx_dv && rx_d == 2'b01) rs <= 2'd1;
            2'd1: if (!rx_dv) rs <= 2'd0;
                  else if (rx_d == 2'b11) begin rs <= 2'd2; rn <= 0; rok <= ctl[0]; hit <= 0; end
                  else if (rx_d != 2'b01) rs <= 2'd3;
            2'd2: begin
                rn <= rn + 1'b1;
                bsh <= {rx_d, bsh[5:2]};
                if (rn[1:0] == 2'b11) begin
                    wsh <= {bv, wsh[23:8]};
                    if (bi < 6 && bv != macsh[7:0]) rok <= 0;
                    if (bi >= 9 && bi < 12) src <= {bv, src[23:8]};
                    if (bi == 12 && bv != 8'h89) rok <= 0;
                    if (bi == 13 && bv != 8'h08) rok <= 0;
                    // service 1 vers service 1, opcode 0
                    if ((bi == 20 || bi == 22) && bv != 8'h01) rok <= 0;
                    if ((bi == 21 || bi == 23 || bi == 24) && bv != 8'h00) rok <= 0;
                    if (bi >= 28 && bi < 32) tok <= {bv, tok[31:8]};
                    if (bi >= 40 && bi < 44) rts <= {bv, rts[31:8]};
                    if (bi == 44) rfpp <= bv;
                    if (bi == 45 && bv != 0) rok <= 0;
                    if (bi == 46 || bi == 47) sid <= {bv, sid[15:8]};
                    if (bi == 48) begin                  // en-tête complet : flux connu ?
                        hit <= rok && tok == token && hits != 0;
                        slot <= hits[0] ? 2'd0 : hits[1] ? 2'd1 : hits[2] ? 2'd2 : 2'd3;
                        slg <= hits[0] ? rlg[1:0] : hits[1] ? rlg[3:2] : hits[2] ? rlg[5:4] : rlg[7:6];
                        if (rok && tok == token && hits != 0) n_rx <= n_rx + 1'b1;
                    end
                    // échantillon complet : rangé trois cycles plus tard (pipeline ci-dessous)
                    p1 <= hit && bi >= 51 && si[1:0] == 2'b11 && si_ok;
                    p1si <= si; p1d <= {bv, wsh};
                end
                if (!rx_dv) rs <= 2'd0;
            end
            2'd3: if (!rx_dv) rs <= 2'd0;
        endcase
    end

    // ---------------------------------------------------------------- séquenceur (c16)
    // Après chaque tick : 16 pas, un par entrée. Entrée c convertie et rangée pour l'émission ;
    // aux pas 0 à 7, sortie c lue dans le tampon de gigue, convertie, rendue au tick suivant.
    wire [31:0] mt = st + off;           // compteur du maître
    reg [31:0] mtl = 0;                  // sa valeur pour l'échantillon en cours de traitement
    always @(posedge c16) if (mtx != mt) begin mtx <= mt; mtt <= ~mtt; end
    reg [4:0] ph = 5'd31;                // 0 à 15 : voie lue ; 31 : repos
    reg [9:0] jra = 0; reg [31:0] jrd = 0;
    always @(posedge c16) jrd <= jb[jra];
    reg [63:0] alive = 0;                // 8 décomptes de 8 bits
    reg [7:0] f1 = 0, f2 = 0, f3 = 0;
    reg [191:0] dacn = 0;
    reg [383:0] pk = 0;                  // crêtes de 24 bits des 16 entrées
    reg [191:0] pko_r = 0;               // crêtes des 8 sorties
    // tampon d'émission : 16 entrées x 64 dates, en anneau (bloc RAM, écrit à 16 MHz, lu à 100 MHz)
    reg [31:0] tb [0:1023];
`ifdef SIM
    initial for (q = 0; q < 1024; q = q + 1) tb[q] = 0;
`endif
    reg twe = 0; reg [9:0] twa = 0; reg [31:0] twd = 0;
    always @(posedge c16) if (twe) tb[twa] <= twd;
    reg [4:0] tone_i = 0;
    reg [23:0] tone;
    always @* case (tone_i[4:0])         // sinus de 32 points (1,5 kHz à 48 kHz), -12 dB
        0: tone = 24'h000000; 1: tone = 24'h063E2E; 2: tone = 24'h0C3EF1; 3: tone = 24'h11C73B;
        4: tone = 24'h16A09E; 5: tone = 24'h1A9B66; 6: tone = 24'h1D906C; 7: tone = 24'h1F6298;
        8: tone = 24'h200000; 9: tone = 24'h1F6298; 10: tone = 24'h1D906C; 11: tone = 24'h1A9B66;
        12: tone = 24'h16A09E; 13: tone = 24'h11C73B; 14: tone = 24'h0C3EF1; 15: tone = 24'h063E2E;
        16: tone = 24'h000000; 17: tone = 24'hF9C1D2; 18: tone = 24'hF3C10F; 19: tone = 24'hEE38C5;
        20: tone = 24'hE95F62; 21: tone = 24'hE5649A; 22: tone = 24'hE26F94; 23: tone = 24'hE09D68;
        24: tone = 24'hE00000; 25: tone = 24'hE09D68; 26: tone = 24'hE26F94; 27: tone = 24'hE5649A;
        28: tone = 24'hE95F62; 29: tone = 24'hEE38C5; 30: tone = 24'hF3C10F; default: tone = 24'hF9C1D2;
    endcase
    wire [3:0] c = ph[3:0];
    // signal de test : -24 dB, sur les entrées désignées
    wire [15:0] tsel = ctl[23:8] >> c;
    // Échantillon de la voie c. Auparavant adc >> ({c, 4'b0} + {c, 3'b0}) : la somme était
    // évaluée sur 7 bits (144 -> 16, 168 -> 40), si bien que les voies 7 et 8 émises vers le
    // réseau étaient les voies 2 et 3 décalées de 8 bits (relevé sur carte le 2026-12-14).
    reg [23:0] adc_c;
    always @* case (c)
        4'd0: adc_c = adc[23:0];
        4'd1: adc_c = adc[47:24];
        4'd2: adc_c = adc[71:48];
        4'd3: adc_c = adc[95:72];
        4'd4: adc_c = adc[119:96];
        4'd5: adc_c = adc[143:120];
        4'd6: adc_c = adc[167:144];
        4'd7: adc_c = adc[191:168];
        4'd8: adc_c = adc[215:192];
        4'd9: adc_c = adc[239:216];
        4'd10: adc_c = adc[263:240];
        4'd11: adc_c = adc[287:264];
        4'd12: adc_c = adc[311:288];
        4'd13: adc_c = adc[335:312];
        4'd14: adc_c = adc[359:336];
        default: adc_c = adc[383:360];
    endcase
    wire [23:0] in_s = tsel[0] ? {{2{tone[23]}}, tone[23:2]} : adc_c;
    wire [23:0] in_a = in_s[23] ? -in_s : in_s;
    // La case de gigue de la voie c sort deux cycles après le pas c (adresse, puis lecture).
    reg [2:0] c1 = 0, c2 = 0; reg v1 = 0, v2 = 0;
    wire [63:0] alsh = alive >> {c2, 3'b0};
    wire [23:0] o_s = alsh[7:0] != 0 ? f2s(jrd) : 24'h0;
    wire [23:0] o_a = o_s[23] ? -o_s : o_s;
    // Choix d'une crête par multiplexeur explicite. Les décalages variables de 384 bits
    // (pk >> 24 c) étaient justes en simulation mais faux une fois synthétisés par XST : le bit 7
    // du décalage était perdu (crêtes 7 et 8 = crêtes 2 et 3 à +48 dB, relevé sur carte le
    // 2026-12-14 ; auparavant, sur 8 bits, la crête 11 et au-delà).
    // (blocs always plutôt qu'une fonction : XST 14.7 synthétise mal les sélections dans une fonction)
    // pki, pko : crêtes de l'entrée et de la sortie du pas en cours ; pkr, pkro : crêtes lues.
    reg [23:0] pki, pkr, pko, pkro;
    always @* case (c)
        4'd0: pki = pk[23:0];
        4'd1: pki = pk[47:24];
        4'd2: pki = pk[71:48];
        4'd3: pki = pk[95:72];
        4'd4: pki = pk[119:96];
        4'd5: pki = pk[143:120];
        4'd6: pki = pk[167:144];
        4'd7: pki = pk[191:168];
        4'd8: pki = pk[215:192];
        4'd9: pki = pk[239:216];
        4'd10: pki = pk[263:240];
        4'd11: pki = pk[287:264];
        4'd12: pki = pk[311:288];
        4'd13: pki = pk[335:312];
        4'd14: pki = pk[359:336];
        default: pki = pk[383:360];
    endcase
    always @* case (reg_a[3:0])
        4'd0: pkr = pk[23:0];
        4'd1: pkr = pk[47:24];
        4'd2: pkr = pk[71:48];
        4'd3: pkr = pk[95:72];
        4'd4: pkr = pk[119:96];
        4'd5: pkr = pk[143:120];
        4'd6: pkr = pk[167:144];
        4'd7: pkr = pk[191:168];
        4'd8: pkr = pk[215:192];
        4'd9: pkr = pk[239:216];
        4'd10: pkr = pk[263:240];
        4'd11: pkr = pk[287:264];
        4'd12: pkr = pk[311:288];
        4'd13: pkr = pk[335:312];
        4'd14: pkr = pk[359:336];
        default: pkr = pk[383:360];
    endcase
    always @* case (c2)
        3'd0: pko = pko_r[23:0];
        3'd1: pko = pko_r[47:24];
        3'd2: pko = pko_r[71:48];
        3'd3: pko = pko_r[95:72];
        3'd4: pko = pko_r[119:96];
        3'd5: pko = pko_r[143:120];
        3'd6: pko = pko_r[167:144];
        default: pko = pko_r[191:168];
    endcase
    always @* case (reg_a[2:0])
        3'd0: pkro = pko_r[23:0];
        3'd1: pkro = pko_r[47:24];
        3'd2: pkro = pko_r[71:48];
        3'd3: pkro = pko_r[95:72];
        3'd4: pkro = pko_r[119:96];
        3'd5: pkro = pko_r[143:120];
        3'd6: pkro = pko_r[167:144];
        default: pkro = pko_r[191:168];
    endcase
    reg go = 0; reg [31:0] gts = 0;                      // un tour d'émission (bascule), sa dernière date
    reg [15:0] n_rx_s1 = 0, n_rx_s2 = 0, n_tx_s1 = 0, n_tx_s2 = 0;
    wire [15:0] n_tx;
    integer qa;
    always @(posedge c16) begin
        f1 <= fresh; f2 <= f1; f3 <= f2;
        n_rx_s1 <= n_rx; n_rx_s2 <= n_rx_s1; n_tx_s1 <= n_tx; n_tx_s2 <= n_tx_s1;
        v1 <= 0; c2 <= c1; v2 <= v1; twe <= 0;
        if (tick) begin
            ph <= 0; mtl <= mt; tone_i <= tone_i + 1'b1;
            dac <= dacn;
            for (qa = 0; qa < 8; qa = qa + 1) if (alive[8*qa +: 8] != 0) alive[8*qa +: 8] <= alive[8*qa +: 8] - 1'b1;
        end else if (!ph[4]) begin
            ph <= (ph == 5'd15) ? 5'd31 : ph + 1'b1;
            if (!ph[3]) begin                            // pas 0 à 7 : sortie c aussi
                jra <= {c[2:0], mtl[6:0] - lat};
                c1 <= c[2:0]; v1 <= 1;
            end
            twe <= 1; twa <= {c, mtl[5:0]}; twd <= s2f(in_s);
            for (qa = 0; qa < 16; qa = qa + 1)
                if (c == qa && in_a > pki) pk[24*qa +: 24] <= in_a;
            if (ph == 5'd15 && mtl[2:0] == 3'b111) begin // toutes les 8 dates : un tour d'émission
                go <= ~go; gts <= mtl;
            end
        end
        if (v2) for (qa = 0; qa < 8; qa = qa + 1) if (c2 == qa) begin
            dacn[24*qa +: 24] <= o_s;
            if (o_a > pko) pko_r[24*qa +: 24] <= o_a;
        end
        for (qa = 0; qa < 8; qa = qa + 1) if (f3[qa] != f2[qa]) alive[8*qa +: 8] <= 8'd255;
        // la lecture d'une crête la remet à zéro
        if (reg_re && reg_a[4]) for (qa = 0; qa < 16; qa = qa + 1) if (reg_a[3:0] == qa) pk[24*qa +: 24] <= 24'h0;
        if (reg_re && reg_a[4:3] == 2'b01) for (qa = 0; qa < 8; qa = qa + 1) if (reg_a[2:0] == qa) pko_r[24*qa +: 24] <= 24'h0;
        reg_rd <= reg_a[4] ? {8'h0, pkr} : reg_a[3] ? {8'h0, pkro} : {n_rx_s2, n_tx_s2};
    end

    // ---------------------------------------------------------------- émission (clk)
    reg [2:0] gos = 0;
    reg pend = 0; reg [1:0] tslot = 0;   // tour en cours, flux en cours
    reg qd = 0; reg [31:0] qend = 0;     // tour en attente et sa dernière date
    reg [31:0] gend = 0;                 // dernière date du tour en cours
    reg act = 0;
    reg [13:0] k = 0;
    reg [5:0] gap = 0;
    reg [31:0] crc = 0;
    reg [31:0] ts0 = 0;
    reg [15:0] n_txr = 0;
    assign n_tx = n_txr;
    // configuration du flux figée au départ de chaque paquet (une reprogrammation en cours
    // d'émission ne tronque pas la trame) : codes des voies 0 à 15 (4 bits, plus le bit de silence)
    // et des voies 16 et 17 (5 bits)
    reg [63:0] cfg = 0; reg [15:0] silq = 0; reg [9:0] xq = 0; reg [5:0] tctq = 0; reg [1:0] tlq = 0;
    reg [5:0] tctl_s; reg [63:0] tcfg_s; reg [15:0] tsil_s; reg [9:0] tx_s; reg [1:0] tlg_s;  // réglages du flux `tslot`
    always @* case (tslot)
        2'd0: begin tctl_s = tctl0; tcfg_s = {tcfx0, tcfg0}; tsil_s = {tsilx[7:0], tsil[7:0]}; tx_s = txx[9:0]; tlg_s = tlg[1:0]; end
        2'd1: begin tctl_s = tctl1; tcfg_s = {tcfx1, tcfg1}; tsil_s = {tsilx[15:8], tsil[15:8]}; tx_s = txx[19:10]; tlg_s = tlg[3:2]; end
        2'd2: begin tctl_s = tctl2; tcfg_s = {32'h0, tcfg2}; tsil_s = {8'hFF, tsil[23:16]}; tx_s = 10'h210; tlg_s = tlg[5:4]; end
        default: begin tctl_s = tctl3; tcfg_s = {32'h0, tcfg3}; tsil_s = {8'hFF, tsil[31:24]}; tx_s = 10'h210; tlg_s = tlg[7:6]; end
    endcase
    wire [5:0] tct = act ? tctq : tctl_s;
    wire [1:0] lg = act ? tlq : tlg_s;
    wire [4:0] fm_s = tlg_s == 2'd0 ? 5'd7 : tlg_s == 2'd1 ? 5'd15 : 5'd31;
    wire due = (gend[4:0] & fm_s) == fm_s;               // ce flux a un paquet complet dans ce tour
    wire [4:0] nch = {tct[5], tct[3:0]};
    wire ten = tct[4] && due;
    // L'octet émis est préparé d'avance : pendant les 8 cycles d'un octet, l'octet d'indice `ni`
    // (le suivant) est lu dans l'en-tête ou le tampon d'émission puis rangé dans `bnext`, en quatre
    // étages (voie du paquet, code de la voie, lecture, octet) : l'octet suivant ne change que 8
    // cycles plus tard.
    // Sans FCS. Un flux sans voie (flux d'horloge du maître vers le serveur) : en-tête seul, complété
    // par des zéros à la longueur minimale d'Ethernet, 60 octets. Jusqu'à 31 voies de 32 échantillons
    // (4 016 octets) : 12 bits.
    wire [11:0] L = nch == 5'd0 ? 12'd60 :
                    12'd48 + (lg == 2'd0 ? {2'b0, nch, 5'b0} : lg == 2'd1 ? {1'b0, nch, 6'b0} : {nch, 7'b0});
    reg [13:0] kf = 0, kf16 = 0;                         // fin des données, fin du FCS (en dibits)
    reg [11:0] ni = 0, nsi = 0;                          // octet suivant, et son rang dans les échantillons
    wire [4:0] tch = lg == 2'd0 ? nsi[9:5] : lg == 2'd1 ? nsi[10:6] : nsi[11:7];     // voie du paquet
    wire [4:0] tpos = lg == 2'd0 ? {2'b0, nsi[4:2]} : lg == 2'd1 ? {1'b0, nsi[5:2]} : nsi[6:2];
    // étage 1 : voie du paquet et date de l'échantillon
    reg [4:0] tch1 = 0; reg [5:0] tpa1 = 0; reg [11:0] ni_1 = 0, nsi_1 = 0;
    // étage 2 : code de la voie (bit 4 : silence)
    reg [4:0] chq; reg [4:0] code2 = 5'h10; reg [5:0] tpa2 = 0; reg [11:0] ni_2 = 0, nsi_2 = 0;
    always @* begin
        case (tch1[3:0])
            4'd0: chq = {silq[0], cfg[3:0]};
            4'd1: chq = {silq[1], cfg[7:4]};
            4'd2: chq = {silq[2], cfg[11:8]};
            4'd3: chq = {silq[3], cfg[15:12]};
            4'd4: chq = {silq[4], cfg[19:16]};
            4'd5: chq = {silq[5], cfg[23:20]};
            4'd6: chq = {silq[6], cfg[27:24]};
            4'd7: chq = {silq[7], cfg[31:28]};
            4'd8: chq = {silq[8], cfg[35:32]};
            4'd9: chq = {silq[9], cfg[39:36]};
            4'd10: chq = {silq[10], cfg[43:40]};
            4'd11: chq = {silq[11], cfg[47:44]};
            4'd12: chq = {silq[12], cfg[51:48]};
            4'd13: chq = {silq[13], cfg[55:52]};
            4'd14: chq = {silq[14], cfg[59:56]};
            default: chq = {silq[15], cfg[63:60]};
        endcase
        if (tch1[4]) chq = tch1[3:1] != 3'd0 ? 5'h10 : tch1[0] ? xq[9:5] : xq[4:0];
    end
    reg [31:0] tbq = 0; reg zq = 0; reg [7:0] hbq = 0, tsbq = 0; reg [11:0] ni1 = 0, nsi1 = 0;
    always @(posedge clk) begin
        tch1 <= tch; tpa1 <= ts0[5:0] + {1'b0, tpos}; ni_1 <= ni; nsi_1 <= nsi;
        code2 <= chq; tpa2 <= tpa1; ni_2 <= ni_1; nsi_2 <= nsi_1;
        tbq <= tb[{code2[3:0], tpa2}];
        zq <= code2[4] | (nch == 5'd0);
        hbq <= hdr[{tslot, ni_2[5:0]}];
        tsbq <= ts0 >> {ni_2[1:0], 3'b000};
        ni1 <= ni_2; nsi1 <= nsi_2;
        kf <= 14'd32 + {L, 2'b00};
        kf16 <= 14'd48 + {L, 2'b00};
    end
    wire [31:0] word = zq ? 32'h0 : tbq;
    reg [7:0] bnext = 0, bcur = 0;
    always @(posedge clk)
        bnext <= (ni1 < 40) ? hbq : (ni1 < 44) ? tsbq : (ni1 < 48) ? hbq : word >> {nsi1[1:0], 3'b000};
    // tx_en (tgl) alterne strictement : k ne change qu'un cycle sur deux. Les comparaisons sur k
    // sont donc rangées dans des registres pendant le cycle creux (valides au cycle actif suivant),
    // l'octet courant et le FCS sortent de registres à décalage : rien ne précède le CRC.
    reg p_pre = 0, p_sfd = 0, p_dat = 0, p_fcs = 0;
    always @(posedge clk) begin
        p_pre <= k < 31;
        p_sfd <= k == 31;
        p_dat <= k < kf;
        p_fcs <= k < kf16;
    end
    wire [1:0] dd = bcur[1:0];
    always @(posedge clk) begin
        gos <= {gos[1:0], go};
        if (gos[2] != gos[1]) begin               // nouveau tour : tout de suite, ou après le tour en cours
            if (!pend) begin pend <= 1; tslot <= 0; gend <= gts; end
            else begin qd <= 1; qend <= gts; end
        end
        if (!pend && qd && gos[2] == gos[1]) begin pend <= 1; tslot <= 0; gend <= qend; qd <= 0; end
        if (tx_en) begin
            if (!act) begin
                txen <= 0; txd <= 0;
                if (gap != 0) gap <= gap - 1'b1;
                else if (pend && !ten) begin         // flux inactif : au suivant
                    if (tslot == 2'd3) begin pend <= 0; tx_hold <= 0; end else tslot <= tslot + 1'b1;
                end else if (pend && !tx_hold) tx_hold <= 1;          // d'abord retenir l'émetteur du processeur
                else if (pend && txq_idle) begin
                    act <= 1; cfg <= tcfg_s; silq <= tsil_s; xq <= tx_s; tctq <= tctl_s; tlq <= tlg_s; ts0 <= gend - {27'b0, fm_s};
                    k <= 0; crc <= 32'hFFFFFFFF; ni <= 0; nsi <= 12'hFD0;
                end
                else if (!pend) tx_hold <= 0;
            end else begin
                k <= k + 1'b1;
                txen <= 1;
                if (p_pre) txd <= 2'b01;
                else if (p_sfd) begin txd <= 2'b11; bcur <= bnext; ni <= 12'd1; nsi <= 12'hFD1; end
                else if (p_dat) begin
                    txd <= dd; crc <= crc2b(crc, dd);
                    if (k[1:0] == 2'b11) begin bcur <= bnext; ni <= ni + 1'b1; nsi <= nsi + 1'b1; end
                    else bcur <= bcur >> 2;
                end
                else if (p_fcs) begin txd <= ~crc[1:0]; crc <= crc >> 2; end
                else begin
                    txen <= 0; txd <= 0; act <= 0; gap <= 6'd48;
                    n_txr <= n_txr + 1'b1;
                    if (tslot == 2'd3) pend <= 0; else tslot <= tslot + 1'b1;
                end
            end
        end
    end
endmodule
