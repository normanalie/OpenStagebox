`timescale 1ns/1ps
// Banc d'essai du système complet du S16 : la gateware entière exécute le vrai firmware.
// Les trames de rx.hex sont injectées sur le port A comme le ferait le PHY ; tout ce que le
// S16 émet est écrit dans tx.txt (une trame par ligne, FCS compris) ; la chaîne JTAG est lue à
// la fin et écrite dans jtag.txt (une ligne de 0 et de 1, premier bit sorti en premier).
// Piloté par tests/sim/test_top.py, qui prépare rx.hex et vérifie les résultats.
//
// rx.hex : pour chaque trame, longueur (2 octets, poids faible d'abord) puis les octets sans
// FCS ; une longueur nulle termine. Longueur FFFF : pause, de la durée donnée par les 2 octets
// suivants en dixièmes de milliseconde.
//
// Le MCU est simulé sur son bus de registres (niveaux de 190 ns) : il écrit 0x0E comme le ferait
// reg_init (0) puis la lecture du sélecteur (position SEL_POS dans les bits 15:14, modèle dans
// le bit 17), et SEL_LATE (si défini) plus tard, après le choix du mode. SEL_POS = -1 : MCU muet.
// À la fin, il lit le registre 0x0F (LED), écrit dans r0f.txt.
//
// Propre au S16 (résultats dans s16.txt, vérifiés par test_top.py) : le MCU simulé écrit 0x0B = 2
// et programme la PLL par SEL1, vue bit à bit sur les billes de la PLL ; il pose le bit 28 de
// 0x0E (resets des cartes) puis émet ses trames d'initialisation sur P11 à 38 400 bauds, que la
// gateware doit recopier sur C6 et L2 et journaliser ; le banc fait varier A7 et L1 et suit T12.
// Préamplis : le MCU simulé tient 16 réglages (GAINS), lit la boîte du port A, et n'envoie aux cartes que
// ce qui change, comme le vrai (48 V une entrée à la fois). Démarrage à froid par défaut : il envoie
// d'abord tout. HOT : il tournait avant la gateware ; rien n'est renvoyé, sa console répond sur U1TX à
// la question reçue sur U1RX. BOARDS : réglages reçus par les cartes, mis à zéro par leur reset. Les
// lignes série vont dix fois plus vite que les vraies (UDIV).
// La PLL simulée multiplie le word clock par PLL_MUL (1024 : synthèse interne, mesurée sur un
// S16 ; 512 : esclave, comme sur le SD8) ; les trames TDM sont comptées sur FS.
`ifndef SEL_POS
`define SEL_POS 2
`endif
`ifndef BOOT_NS
`define BOOT_NS 22000000
`endif
`ifndef TAIL_NS
`define TAIL_NS 30000000
`endif
`ifndef PLL_MUL
`define PLL_MUL 1024
`endif
`ifndef GAINS
`define GAINS 128'h8103_0b91_0502_8013_078c_010a_0093_0485
`endif
module tb_top;
    reg mcu_loop = 0, mcu_stop = 0, mcu_busy = 0;
    integer fgain;
    localparam UBIT = 2625;              // 42 périodes de 16 MHz
    reg clk100 = 0; always #5 clk100 = ~clk100;
    reg clk16 = 0; always #31.25 clk16 = ~clk16;
    reg drck = 0, shift = 0;
    wire tdo;
    wire rclk0, rclk1, txen0, txen1, n_phyrst, mdc, miso;
    wire [1:0] txd0, txd1;
    reg dv = 0; reg [1:0] rxd = 0;
    reg sck = 0, sel0_n = 1, sel1_n = 1, mosi = 0;
    reg u1tx = 1; wire u1rx;
    reg u2tx = 1, ado_rx = 1, da_rx = 1;
    wire ado_tx, da_tx, u2rx, ad_reset, da_reset;
    wire adc_mclk, adc_bclk, adc_fs, dac_mclk, dac_bclk, dac_fs, dac_d0;
    wire mdio; pullup (mdio);            // pas de PHY : tous les registres lus valent FFFF (lien établi)
    wire [1023:0] dbg;
    // VU-mètre de façade : modèle de 74HC595 (décalage sur SCK, recopie sur le front montant du verrou)
    wire met_sdo, met_sck, met_cs;
    reg [7:0] met_sr = 0, met_q = 0; integer met_n = 0;
    always @(posedge met_sck) met_sr = {met_sr[6:0], met_sdo};
    always @(posedge met_cs) if ($realtime > 1) begin met_q = met_sr; met_n = met_n + 1; end

    // Modèle de la PLL : PLL_MUL fois le word clock reçu, période recalculée à chaque front.
    wire pll_in, pll_cs_n, pll_din, pll_sck;
    reg pll_out = 0;
    realtime tp = 0, per = 0;
    always @(posedge pll_in) begin if (tp != 0) per = ($realtime - tp) / (2.0 * `PLL_MUL); tp = $realtime; end
    always begin if (per > 0) #(per) pll_out = ~pll_out; else #1000; end

    top #(.RSTW(6), .UDIV(42), .GATE(160000)) dut (.fpgaclk(1'b0),
        .phy0_rclk(rclk0), .phy0_txen(txen0), .phy0_txd(txd0), .phy0_dv(dv), .phy0_err(1'b0), .phy0_rxd(rxd),
        .phy1_rclk(rclk1), .phy1_txen(txen1), .phy1_txd(txd1), .phy1_dv(1'b0), .phy1_err(1'b0), .phy1_rxd(2'b00),
        .n_phyrst(n_phyrst), .phymdc(mdc), .phymdio(mdio),
        .spi_clk(sck), .sel0_n(sel0_n), .sel1_n(sel1_n), .spi_mosi(mosi), .spi_miso(miso),
        .u1tx(u1tx), .u1rx(u1rx),
        .pll_in(pll_in), .pll_cs_n(pll_cs_n), .pll_din(pll_din), .pll_sck(pll_sck), .pll_out(pll_out),
        .adc_mclk(adc_mclk), .adc_bclk(adc_bclk), .adc_fs(adc_fs), .adc_d0(1'b0), .adc_d1(1'b0),
        .dac_mclk(dac_mclk), .dac_bclk(dac_bclk), .dac_fs(dac_fs), .dac_d0(dac_d0),
        .u2tx_mcu(u2tx), .u2rx_mcu(u2rx), .ado_tx(ado_tx), .da_tx(da_tx), .ado_rx(ado_rx), .da_rx(da_rx),
        .ad_reset(ad_reset), .da_reset(da_reset),
        .met_sdo(met_sdo), .met_sck(met_sck), .met_cs(met_cs),
        .sim_clk100(clk100), .sim_clk16(clk16), .sim_dbg(dbg),
        .sim_drck(drck), .sim_shift(shift), .sim_tdo(tdo));

    function [31:0] crc8(input [31:0] c, input [7:0] b);
        integer k; reg [31:0] r;
        begin
            r = c ^ b;
            for (k = 0; k < 8; k = k + 1) r = r[0] ? (r >> 1) ^ 32'hEDB88320 : r >> 1;
            crc8 = r;
        end
    endfunction

    // ---------------------------------------------------------------- vers le S16
    // Le PHY change ses sorties 8 ns après le front montant de l'horloge qu'il reçoit.
    task send_byte(input [7:0] b);
        integer k;
        for (k = 0; k < 4; k = k + 1) begin @(posedge rclk0); #8 dv = 1; rxd = b >> (2 * k); end
    endtask
    reg [7:0] rx [0:65535];
    integer pos = 0, n, i, nsent = 0;
    reg [31:0] c;
    task send_frame;
        begin
            c = 32'hFFFFFFFF;
            for (i = 0; i < 7; i = i + 1) send_byte(8'h55);
            send_byte(8'hD5);
            for (i = 0; i < n || i < 60; i = i + 1) begin
                send_byte(i < n ? rx[pos + i] : 8'h00);
                c = crc8(c, i < n ? rx[pos + i] : 8'h00);
            end
            c = ~c;
            for (i = 0; i < 4; i = i + 1) send_byte(c >> (8 * i));
            @(posedge rclk0); #8 dv = 0; rxd = 0;
            nsent = nsent + 1;
        end
    endtask

    // ---------------------------------------------------------------- depuis le S16
    integer ftx, fst, nd = 0, ntx = 0;
    reg [7:0] cur = 0; reg started = 0; reg txp = 0;
    always @(posedge rclk0) begin
        txp <= txen0;
        if (txen0) begin
            if (!started) begin if (txd0 == 2'b11) begin       // délimiteur : compteur du maître à cet instant
                started <= 1; nd <= 0; $fwrite(fst, "%08x\n", dut.au.mt);
            end end
            else begin
                cur = {txd0, cur[7:2]};
                nd <= nd + 1;
                if (nd % 4 == 3) $fwrite(ftx, "%02x", cur);
            end
        end else if (txp) begin $fwrite(ftx, "\n"); started <= 0; ntx = ntx + 1; end
    end
    // horloges des convertisseurs : MCLK = BCLK, jeux ADC et DAC identiques ; trames comptées sur FS
    integer nfs = 0, nclk = 0;
    always @(posedge adc_fs) nfs = nfs + 1;
    always @(adc_mclk or adc_bclk or adc_fs or dac_mclk or dac_bclk or dac_fs) #0.001
        if (adc_mclk !== adc_bclk || dac_mclk !== dac_bclk || adc_mclk !== dac_mclk || adc_fs !== dac_fs) nclk = nclk + 1;
    always @(posedge clk100) if (txen1 || txd1 != 0) begin $display("ERREUR : émission sur le port B"); $finish; end
    always @(posedge clk16) if (dut.trap) begin
        $display("ERREUR : arrêt du processeur, pc=%h", dut.cpu.cpu.pc); $finish;
    end

    // ---------------------------------------------------------------- MCU simulé
    task mcu_frame(input typ, input [31:0] v, output [31:0] rd);
        integer k; reg [32:0] w;
        begin
            w = {typ, v}; rd = 0;
            sel0_n = 0; #400;
            for (k = 32; k >= 0; k = k - 1) begin
                mosi = w[k]; #190 sck = 1; #100 if (k < 32) rd = {rd[30:0], miso}; #90 sck = 0;
            end
            #200 sel0_n = 1; #400;
        end
    endtask
    reg [31:0] mdummy, r0f, ver;
    task mcu_wr(input [31:0] a, input [31:0] d); begin mcu_frame(1, a & 32'h7fffffff, mdummy); mcu_frame(0, d, mdummy); end endtask
    task mcu_rd(input [31:0] a, output [31:0] d); begin mcu_frame(1, a | 32'h80000000, mdummy); mcu_frame(0, 0, d); end endtask
    // bus des périphériques (SEL1) : octets, poids fort en premier
    task mcu_spi(input [47:0] b, input integer nb);
        integer k;
        begin
            sel1_n = 0; #300;
            for (k = nb * 8 - 1; k >= 0; k = k - 1) begin mosi = b[k]; #190 sck = 1; #190 sck = 0; end
            #300 sel1_n = 1; mosi = 0; #1000;
        end
    endtask
    // UART2 du MCU : 8N1
    task uart(input [7:0] c);
        integer k;
        begin
            u2tx = 0; #(UBIT);
            for (k = 0; k < 8; k = k + 1) begin u2tx = c[k]; #(UBIT); end
            u2tx = 1; #(UBIT);
        end
    endtask
    localparam [8*20-1:0] INIT = "*0R:W018B#*1R:W018B#";
    // PLL : octets vus pendant sa sélection ; activité hors sélection comptée
    reg [63:0] pll_rx = 0; integer pll_bits = 0, pll_glitch = 0;
    always @(posedge pll_sck) begin pll_rx = {pll_rx[62:0], pll_din}; pll_bits = pll_bits + 1; end
    always @(pll_sck or pll_din) if (pll_cs_n && (pll_sck || pll_din)) pll_glitch = pll_glitch + 1;
    // recopie série et retours : écarts comptés après 1 ns (logique combinatoire)
    integer tx_bad = 0, tx_edges = 0, rx_bad = 0;
    always @(u2tx or ado_tx or da_tx) #1 begin
        if (ado_tx !== u2tx || da_tx !== u2tx) tx_bad = tx_bad + 1;
    end
    always @(negedge u2tx) tx_edges = tx_edges + 1;
    always @(ado_rx or da_rx or u2rx) #1 if (u2rx !== (ado_rx & da_rx)) rx_bad = rx_bad + 1;
    // resets des cartes : niveau avant et après le bit 28
    reg rst_before = 1'bx, rst_after = 1'bx; integer rst_diff = 0;
    always @(ad_reset or da_reset) #1 if (ad_reset !== da_reset) rst_diff = rst_diff + 1;
    integer fr, k;
    initial begin
        #500000;
        if (`SEL_POS >= 0) begin
            mcu_rd(32'h10, ver);                         // version de la gateware
            mcu_wr(32'h0E, 32'h0);                       // reg_init
            mcu_spi(48'h000000000000, 1);                // 0x0B encore à 0 : rien vers la PLL
            mcu_wr(32'h0B, 2);
            mcu_spi(48'h9E86003126E9, 6);                // rapport du mode interne 48 kHz
            mcu_wr(32'h0B, 1); mcu_spi(48'hA5, 1);       // autres valeurs : rien vers la PLL
            mcu_wr(32'h0B, 2);
            rst_before = ad_reset;
            #500000 mcu_wr(32'h0E, (`SEL_POS << 14) | 32'h20000 | 32'h18000000);
            #1000 rst_after = ad_reset;
            for (k = 19; k >= 0; k = k - 1) uart(INIT[8*k +: 8]);
            ado_rx = 0; #1000 da_rx = 0; #1000 ado_rx = 1; #1000 da_rx = 1; #1000 ado_rx = 0; #1000 ado_rx = 1;
        end else begin
            rst_before = ad_reset; #500000 rst_after = ad_reset;
        end
        if (`SEL_POS >= 0) mcu_loop = 1;
    end

    // ---------------------------------------------------------------- préamplis : MCU et cartes
    reg [7:0] tab [0:15], sent [0:15], board [0:15];
    integer nbox = 0, nq = 0, m, h, on48;
    reg [31:0] mbw [0:14];
    reg [31:0] mbs; reg [15:0] mbc;
    reg asked = 0, half = 0, late = 0;
    initial for (m = 0; m < 16; m = m + 1) begin
        tab[m] = `GAINS >> (8 * m); board[m] = 8'hEE;
`ifdef HOT
        sent[m] = tab[m];
`else
        sent[m] = 8'h40;
`endif
    end
    task board_frame(input integer n, input [7:0] v);
        begin
            uart("*"); uart(n < 8 ? "1" : "0"); uart("G"); uart("0" + (~n & 7)); uart("0");
            uart("0" + v[6:0] / 10); uart("0" + v[6:0] % 10); uart(v[7] ? "1" : "0"); uart("#");
            sent[n] = v; if (ad_reset) board[n] = v;
            $fwrite(fgain, "%0d %02x\n", n, v);
        end
    endtask
    task cons(input [7:0] c0);
        integer q;
        begin u1tx = 0; #(UBIT); for (q = 0; q < 8; q = q + 1) begin u1tx = c0[q]; #(UBIT); end u1tx = 1; #(UBIT); end
    endtask
    function [7:0] hx(input [3:0] v); hx = v < 10 ? "0" + v : "A" + v - 10; endfunction
    // console : question reçue sur U1RX
    reg [7:0] ub; reg [8*13-1:0] uq = 0; integer un;
    always begin
        @(negedge u1rx) #(UBIT * 3 / 2) for (un = 0; un < 8; un = un + 1) begin ub[un] = u1rx; #(UBIT); end
        uq = {uq[8*12-1:0], ub};
        if (uq == {"r2000017c 40", 8'h0D}) begin asked = 1; nq = nq + 1; end
    end
    initial begin
        fgain = $fopen("gains.txt", "w");
        wait (mcu_loop);
        while (!mcu_stop) begin
            #500000 mcu_busy = 1;
`ifdef SEL_LATE
            if (!late && $realtime > `BOOT_NS + 3500000) begin late = 1; mcu_wr(32'h0E, (`SEL_LATE << 14) | 32'h18020000); end
`endif
            if (asked) begin
                asked = 0;
                for (m = 0; m < 64; m = m + 1) begin
                    if (m % 16 == 0) begin
                        for (h = 7; h >= 0; h = h - 1) cons(hx((32'h2000017C + m) >> (4 * h)));
                        cons(":");
                    end
                    cons(" "); cons(hx(m % 4 ? 0 : tab[m / 4][7:4])); cons(hx(m % 4 ? 0 : tab[m / 4][3:0]));
                    if (m % 16 == 15) begin cons(13); cons(10); end
                end
            end
            mcu_rd(32'h43002, mbs);
            if (mbs[0]) begin
                for (m = 0; m < 15; m = m + 1) mcu_rd(32'h42000 + m, mbw[m]);
                mbc = mbw[1] ^ mbw[1] >> 16;
                for (m = 2; m < 15; m = m + 1) mbc = mbc - (mbw[m][15:0] ^ mbw[m][31:16]);
                if (mbw[0][15:0] == 16'h0F01 && mbw[0][31:16] == ~mbc[15:0]) begin
                    for (m = 0; m < 16; m = m + 1) tab[m] = mbw[2 + m / 4] >> (8 * (m % 4));
                    nbox = nbox + 1;
                end else $display("ERREUR : message de préamplis faux");
                mcu_wr(32'h43002, 1);
            end
            for (m = 0; m < 16; m = m + 1)
                if (tab[m][6:0] != sent[m][6:0] || (sent[m][7] && !tab[m][7])) board_frame(m, {tab[m][7] & sent[m][7], tab[m][6:0]});
            half = ~half;
            if (half) begin
                on48 = -1;
                for (m = 15; m >= 0; m = m - 1) if (tab[m][7] && !sent[m][7]) on48 = m;
                if (on48 >= 0) board_frame(on48, tab[on48]);
            end
            mcu_busy = 0;
        end
    end

    // ---------------------------------------------------------------- déroulement
    integer fj, before, t;
    initial begin
        $readmemh("rx.hex", rx);
        ftx = $fopen("tx.txt", "w"); fst = $fopen("txst.txt", "w");
        #(`BOOT_NS);                     // démarrage du firmware, choix du mode
        n = rx[pos] | rx[pos + 1] << 8;
        while (n != 0) begin
            pos = pos + 2;
            if (n == 16'hFFFF) begin     // pause : durée en dixièmes de milliseconde
                #(100000 * (rx[pos] | rx[pos + 1] << 8));
                pos = pos + 2;
            end else begin
                before = ntx;
                send_frame;
                // attendre la réponse (au plus 6 ms), puis un temps mort
                for (t = 0; t < 600 && ntx == before; t = t + 1) #10000;
                #300000;
                pos = pos + n;
            end
            n = rx[pos] | rx[pos + 1] << 8;
        end
        #(`TAIL_NS - 2000000);           // laisser tourner le travail périodique (échanges d'horloge)
        mcu_stop = 1; wait (!mcu_busy); #600000;
        nfs = 0; met_n = 0; #2000000;    // trames TDM et envois vers le VU-mètre sur 2 ms
        fr = $fopen("s16.txt", "w");
        $fwrite(fr, "version %08x\npll %0d %h %0d\ntx %0d %0d\nrx %0d\nreset %b %b %0d\nfs %0d\ndiv4 %0d\nclocks %0d\nmeter %02x %02x %0d\n",
                ver, pll_bits, pll_rx[47:0], pll_glitch, tx_bad, tx_edges, rx_bad, rst_before, rst_after, rst_diff,
                nfs, dut.div4, nclk, met_q, dut.fmeter, met_n);
        $fwrite(fr, "gains");
        for (i = 0; i < 16; i = i + 1) $fwrite(fr, " %02x", board[i]);
        $fwrite(fr, "\nmessages %0d %0d\n", nbox, nq);
        $fclose(fr);
        mcu_rd(32'h0F, r0f);
        fr = $fopen("r0f.txt", "w"); $fwrite(fr, "%08x\n", r0f); $fclose(fr);
        // lecture de la chaîne JTAG
        fj = $fopen("jtag.txt", "w");
        shift = 0; #100 drck = 1; #100 drck = 0; shift = 1;
        for (i = 0; i < 15360; i = i + 1) begin #50 $fwrite(fj, "%b", tdo); drck = 1; #50 drck = 0; end
        $fwrite(fj, "\n"); $fclose(fj); $fclose(ftx); $fclose(fst); $fclose(fgain);
        $display("tb_top : %0d trames injectées, %0d émises", nsent, ntx);
        $finish;
    end
endmodule
