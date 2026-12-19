// Esclave du bus de registres du MCU (STM32 du S16), suréchantillonné. Repris de la cible SD8
// (validé sur un SD8 avec le firmware MCU 3.1) : même trame ; seuls changent la version attendue
// et l'absence de chaîne de préamplis sur le bus des périphériques.
//
// Les trois lignes du bus sont échantillonnées à 16 MHz (l'horloge du quartz, disponible dès
// la fin de la configuration, sans attendre le DCM) : un rebond sur un front ne peut plus
// compter pour une impulsion. Avec le firmware 3.1, chaque niveau de SCK
// dure environ 190 ns (3 périodes de 16 MHz) et le MCU lit MISO environ 400 ns après le
// front descendant ; la réponse est posée au plus tard 200 ns après ce front.
//
// Protocole :
//  - trame = SEL0 à 0, 33 bits, poids fort en premier, validés sur front montant de SCK ;
//    1er bit : 1 = adresse, 0 = donnée ;
//  - écriture : trame adresse (bit 31 à 0) puis trame donnée ;
//  - lecture : trame adresse avec bit 31 à 1, puis trame « donnée » pendant laquelle le MCU
//    lit MISO après chacun des fronts montants 2 à 33.
// Bus SPI « périphériques » (SEL1 à 0, octets, poids fort en premier, front montant) : sur le
// S16 le MCU n'y parle qu'à la PLL (registre 0x0B à 2). Ici il est seulement journalisé.
//
// Journaux (premiers événements depuis la configuration, puis arrêt quand ils sont pleins) :
//  - trames : 128 mots de 64 bits {type, lecture, nb de fronts[5:0], date[23:0], valeur[31:0]}
//    (date en unités de 64 µs ; valeur = mot reçu, ou mot renvoyé pour une trame de lecture) ;
//  - écritures : 64 mots de 64 bits {adresse, donnée} ;
//  - SPI périphériques : 256 mots de 16 bits {début de transaction, r0b[2:0], 0000, octet}.
//
// Boîte de réception auxiliaire du port A (émulée, docs/hardware/behringer/sd8/audio-converters-and-preamps.md) : le
// processeur y dépose un message de 16 mots au plus (mb_we, mb_a, mb_wd) puis le déclare plein
// (mb_go). Le MCU lit l'état en 0x43002 (bit 0 = tampon 0 plein), les mots en 0x42000 + i, et
// acquitte en écrivant 1 en 0x43002. Le tampon 1 (0x42100) reste toujours vide.
//
// Préamplis et convertisseurs : sur le S16 le MCU les commande lui-même par trames série (USART2)
// vers les cartes filles, recopiées par top.v ; ce module n'a pas de chaîne de 74HCT595 à servir.
module mcu_bus #(parameter VERSION = 32'h80030002)(   // attendu par le MCU dans le registre 0x10
    input clk,                           // 16 MHz
    input sck, input sel0_n, input sel1_n, input mosi,
    output reg miso = 0, output reg miso_oe = 0,
    // registre 0x0F : bit 31 « fonctionnement normal », bits 3:0 motifs des LED (voir plus bas)
    input run, input [1:0] link, input [3:0] led,
    output reg [31:0] r0e = 0, output reg [31:0] r0b = 0,
    output reg [15:0] r0e_n = 0,         // écritures du registre 0x0E depuis la configuration
    output reg [31:0] last_addr = 0, output reg [31:0] last_data = 0,
    output reg [31:0] last_raddr = 0, output reg [31:0] last_rval = 0,
    output reg [15:0] wcount = 0, output reg [15:0] rcount = 0,
    output reg [15:0] nframes = 0, output reg [15:0] nbad = 0, output reg [15:0] nspi = 0,
    output reg [3:0] minlo = 4'hF, output reg [3:0] minhi = 4'hF,
    output reg [7:0] fptr = 0, output reg [7:0] wptr = 0, output reg [8:0] sptr = 0,
    input [6:0] fra, output [63:0] frd,
    input [5:0] wra, output [63:0] wrd,
    input [7:0] sra, output [15:0] srd,
    input mb_we, input [3:0] mb_a, input [31:0] mb_wd, input mb_go,
    output reg mb_full = 0, output reg [15:0] mb_acks = 0, output reg [15:0] mb_reads = 0);

    // Registre 0x0F, lu par le MCU toutes les 100 ms pour ses LED (docs/developer/firmware-architecture.md
    // § 1 ter) : bit 2 = port A sans lien, bit 3 = port B sans lien, bits 0 et 1 = défaut A et B.
    // Les bits 3:0 viennent du firmware (`led`), avec une sécurité : une absence réelle de lien
    // met toujours le bit « sans lien » à 1. Le firmware peut ajouter « sans lien », jamais
    // masquer une perte de lien (le MCU ne lit la boîte du port A que si le bit 2 est à 0).
    wire [31:0] status = {run, 27'b0, led[3], led[2] | ~link[0], led[1:0]};

    reg [63:0] fmem [0:127];
    reg [63:0] wmem [0:63];
    reg [15:0] smem [0:255];
    integer q;
    initial begin
        for (q = 0; q < 128; q = q + 1) fmem[q] = 0;
        for (q = 0; q < 64; q = q + 1) wmem[q] = 0;
        for (q = 0; q < 256; q = q + 1) smem[q] = 0;
    end
    assign frd = fmem[fra];
    assign wrd = wmem[wra];
    assign srd = smem[sra];

    // Synchronisation (2 bascules) puis détection de fronts.
    reg [2:0] ck = 3'b111, s0 = 3'b111, s1 = 3'b111;
    reg [1:0] mo = 0;
    always @(posedge clk) begin
        ck <= {ck[1:0], sck}; s0 <= {s0[1:0], sel0_n}; s1 <= {s1[1:0], sel1_n};
        mo <= {mo[0], mosi};
    end
    wire rise = ck[2:1] == 2'b01, fall = ck[2:1] == 2'b10;
    wire sel0 = !s0[1], sel0_end = s0[2:1] == 2'b01;
    wire sel1 = !s1[1];
    wire m = mo[1];

    reg [23:0] ts = 0;
    reg [9:0] pre = 0;
    always @(posedge clk) begin pre <= pre + 1'b1; if (pre == 0) ts <= ts + 1'b1; end

    reg [5:0] cnt = 0;                   // fronts montants depuis le début de la trame
    reg typ = 0;
    reg [31:0] sh = 0;
    reg [31:0] addr = 0;
    wire [31:0] din = {sh[30:0], m};
    wire rdframe = !typ && addr[31];

    reg [31:0] mbm [0:15];
`ifdef SIM
    initial for (q = 0; q < 16; q = q + 1) mbm[q] = 0;
`endif
    always @(posedge clk) if (mb_we) mbm[mb_a] <= mb_wd;
    wire [31:0] mbq = mbm[addr[3:0]];

    reg [31:0] val;
    always @* begin
        if (addr[30:4] == 27'h4200) val = mbq;
        else case (addr[30:0])
            31'h10: val = VERSION;
            31'h0F: val = status;
            31'h43002: val = {31'b0, mb_full};
            default: val = 32'h0;
        endcase
    end
    wire [5:0] bi = 6'd32 - cnt;

    // Durée de chaque niveau de SCK pendant une trame, en périodes de 16 MHz.
    reg [3:0] w = 0;
    reg wv = 0;                          // w mesure un niveau complet (pas le premier d'une trame)

    reg fwe = 0, wwe = 0, swe = 0;
    reg [63:0] fd = 0, wd = 0;
    reg [15:0] sd = 0;
    reg [2:0] sn = 0;
    reg [7:0] ss = 0;
    reg sfirst = 0;

    always @(posedge clk) begin
        fwe <= 0; wwe <= 0; swe <= 0;

        // ---- bus de registres
        if (!sel0) begin cnt <= 0; miso_oe <= 0; wv <= 0; end
        else begin
            if (rise || fall) begin
                w <= 0; wv <= 1;
                if (wv && rise && w < minlo) minlo <= w;
                if (wv && fall && w < minhi) minhi <= w;
            end else if (w != 4'hF) w <= w + 1'b1;

            if (rise) begin
                if (cnt != 6'd63) cnt <= cnt + 1'b1;
                if (cnt == 0) typ <= m; else if (cnt <= 6'd32) sh <= din;
                if (cnt == 6'd32) begin                  // 33e front : trame complète
                    if (typ) begin
                        addr <= din; last_addr <= din;
                        if (din[31]) begin rcount <= rcount + 1'b1; last_raddr <= din; end
                    end else if (!addr[31]) begin
                        last_data <= din; wcount <= wcount + 1'b1;
                        if (addr[30:0] == 31'h0E) begin r0e <= din; r0e_n <= r0e_n + 1'b1; end
                        if (addr[30:0] == 31'h0B) r0b <= din;
                        if (addr[30:0] == 31'h43002 && din[0]) begin mb_full <= 0; mb_acks <= mb_acks + 1'b1; end
                        wd <= {addr, din}; wwe <= 1;
                    end else begin
                        last_rval <= val;
                        if (addr[30:4] == 27'h4200 && addr[3:0] == 4'd0 && mb_full) mb_reads <= mb_reads + 1'b1;
                    end
                end
            end
            // Front descendant n° k + 1 (k fronts montants déjà vus) : présenter le bit 32 - k.
            if (fall && rdframe && cnt >= 1 && cnt <= 6'd32) begin
                miso <= val[bi[4:0]]; miso_oe <= 1;
            end
        end
        if (sel0_end && cnt != 0) begin
            nframes <= nframes + 1'b1;
            if (cnt != 6'd33) nbad <= nbad + 1'b1;
            fd <= {typ, rdframe, cnt, ts, rdframe ? val : sh}; fwe <= 1;
        end
        if (fwe && !fptr[7]) begin fmem[fptr[6:0]] <= fd; fptr <= fptr + 1'b1; end
        if (wwe && !wptr[6]) begin wmem[wptr[5:0]] <= wd; wptr <= wptr + 1'b1; end

        if (mb_go) mb_full <= 1;
        // ---- bus SPI périphériques (écoute seule)
        if (!sel1) begin sn <= 0; sfirst <= 1; end
        else if (rise) begin
            ss <= {ss[6:0], m}; sn <= sn + 1'b1;
            if (sn == 3'd7) begin
                sd <= {sfirst, r0b[2:0], 4'h0, ss[6:0], m}; swe <= 1; sfirst <= 0;
                nspi <= nspi + 1'b1;
            end
        end
        if (swe && !sptr[8]) begin smem[sptr[7:0]] <= sd; sptr <= sptr + 1'b1; end
    end
endmodule
