// S16 SoundGrid : le S16 se présente sur un réseau SoundGrid (identité STG-1608 ou IOX, 16 entrées
// et 8 sorties) ; le MCU d'origine garde la façade, la PLL, les cartes filles et les préamplis.
//
//  - port A : MAC RMII (eth_rxq, eth_txq) relié au processeur RV32I (soc.v), qui exécute le
//    firmware fw/ ; port B : horloge et lien seulement, rien n'est émis ;
//  - bus de registres du MCU (mcu_bus.v) : mêmes réponses que pour le SD8, sauf la version
//    (0x80030002, celle qu'attend le MCU du S16), pour que le MCU d'origine démarre ;
//  - PLL CS2000 : le MCU la programme par son bus des périphériques avec le registre 0x0B à 2
//    (0 sur le SD8) ; c'est le seul périphérique de ce bus sur le S16 ;
//  - cartes filles : le MCU leur parle lui-même en série (USART2, 38 400 bauds, bille P11) ; la
//    ligne est recopiée telle quelle vers les cartes d'entrée (C6) et la carte des sorties (L2),
//    et journalisée. Leurs retours (A7, L1) sont des ENTRÉES (L1 reçoit la sortie d'une porte de
//    la carte des sorties : ne jamais la piloter) ; leur ET va vers le MCU (T12). Resets des
//    microcontrôleurs des cartes (C7, N3) : bit 28 du registre 0x0E, comme le reset des
//    convertisseurs du SD8 ;
//  - convertisseurs (rtl/audio/adda.v) : horloges ADC et DAC sur deux jeux de billes, BCLK =
//    MCLK = 256 x Fs quel que soit le rapport de la PLL (512 ou 1024 x Fs, mesuré) ; deux lignes
//    de données ADC, B6 (IN 1-8) et A6 (IN 9-16), créneaux remis dans l'ordre des entrées ;
//  - VU-mètre de façade (rtl/front_meter.v) : un 74HC595 sur A4, B4, A3, motif du firmware ;
//  - état, console du firmware et lignes série relus par JTAG (USER1, 15 360 bits ; les 13 312
//    premiers ont la disposition de la cible SD8) ; registres de mise au point écrits par JTAG (USER2).
// Toutes les autres billes restent des entrées (tirage vers le bas, réglage de BitGen).
module top #(
    parameter RXPHASE = 3,               // instant d'échantillonnage de la réception, voir plus bas
    parameter RSTW = 22,
    parameter UDIV = 417,                // lignes série du MCU : 38 400 bauds à 16 MHz
    parameter GATE = 16000000)(          // porte de mesure de la PLL, en cycles de 16 MHz
    input fpgaclk,
    output phy0_rclk, output phy0_txen, output [1:0] phy0_txd,
    input phy0_dv, input phy0_err, input [1:0] phy0_rxd,
    output phy1_rclk, output phy1_txen, output [1:0] phy1_txd,
    input phy1_dv, input phy1_err, input [1:0] phy1_rxd,
    output n_phyrst, output phymdc, inout phymdio,
    input spi_clk, input sel0_n, input sel1_n, input spi_mosi, inout spi_miso,
    input u1tx, output u1rx,
    // PLL audio CS2000 : word clock fourni, port de configuration, horloge restituée
    output pll_in, output pll_cs_n, output pll_din, output pll_sck, input pll_out,
    // convertisseurs : ADC (B6 = IN 1-8, A6 = IN 9-16) et DAC, horloges séparées
    output adc_mclk, output adc_bclk, output adc_fs, input adc_d0, input adc_d1,
    output dac_mclk, output dac_bclk, output dac_fs, output dac_d0,
    // cartes filles : UART2 du MCU recopiée, retours, resets de leurs microcontrôleurs
    input u2tx_mcu, output u2rx_mcu, output ado_tx, output da_tx, input ado_rx, input da_rx,
    output ad_reset, output da_reset,
    // VU-mètre de façade : 74HC595 (données A4, horloge B4, verrou A3)
    output met_sdo, output met_sck, output met_cs
`ifdef SIM
    , input sim_clk100, input sim_clk16, output [1023:0] sim_dbg,
    input sim_drck, input sim_shift, output sim_tdo
`endif
    );

    localparam MAGIC = 32'h53475630;     // "SGV0"
    localparam HDR = 1024;               // bits d'état avant les journaux

    // ---------------------------------------------------------------- horloges
    // clk16 : le quartz tel quel (processeur, bus du MCU). clk : 100 MHz par DCM (Ethernet).
    wire clk, locked, clk16;
`ifdef SIM
    assign clk = sim_clk100;
    assign clk16 = sim_clk16;
    assign locked = 1'b1;
`else
    wire clkfx, c16i;
    IBUFG ib16 (.I(fpgaclk), .O(c16i));
    BUFG bg16 (.I(c16i), .O(clk16));
    DCM_SP #(.CLKIN_PERIOD(62.5), .CLKFX_MULTIPLY(25), .CLKFX_DIVIDE(4),
             .CLK_FEEDBACK("NONE"), .STARTUP_WAIT("FALSE"))
        dcm (.CLKIN(c16i), .CLKFB(1'b0), .RST(1'b0), .PSEN(1'b0), .PSCLK(1'b0),
             .PSINCDEC(1'b0), .DSSEN(1'b0), .CLKFX(clkfx), .LOCKED(locked));
    BUFG bg (.I(clkfx), .O(clk));
`endif

    // tgl bascule à 100 MHz : l'horloge RMII (50 MHz) est sa copie retardée d'un cycle.
    reg tgl = 0;
    always @(posedge clk) tgl <= ~tgl;
    (* IOB = "TRUE", KEEP = "TRUE" *) reg rclk0 = 0;
    (* IOB = "TRUE", KEEP = "TRUE" *) reg rclk1 = 0;
    always @(posedge clk) begin rclk0 <= ~tgl; rclk1 <= ~tgl; end
    assign phy0_rclk = rclk0;
    assign phy1_rclk = rclk1;

    // Reset des PHY : maintenu à 0 un moment après le verrouillage du DCM, horloge présente.
    reg [RSTW:0] rstc = 0;
    always @(posedge clk) if (!locked) rstc <= 0; else if (!rstc[RSTW]) rstc <= rstc + 1'b1;
    assign n_phyrst = rstc[RSTW];

    // Reset du processeur : relâché peu après le DCM, dans le domaine 16 MHz.
    reg [7:0] cr = 0;
    reg [1:0] lks = 0;
    always @(posedge clk16) begin
        lks <= {lks[0], locked};
        if (!lks[1]) cr <= 0; else if (!cr[7]) cr <= cr + 1'b1;
    end
    wire resetn = cr[7];

    // ---------------------------------------------------------------- réception RMII
    // Chaque entrée est prise sur les deux fronts du 100 MHz, soit 4 instants par bit RMII.
    // RXPHASE choisit lequel sert : 0, 1, 2, 3 = 0, 15, 10 et 5 ns après le front montant de
    // l'horloge RMII vue du FPGA. Les 4 ont reçu 300 000 trames sans erreur sur cette carte
    // (gateware d'essai sd8_eth2) ; 3 est le plus éloigné de l'instant où le PHY change ses sorties.
    wire [3:0] in0 = {phy0_err, phy0_dv, phy0_rxd};
    wire [3:0] in1 = {phy1_err, phy1_dv, phy1_rxd};
    wire [3:0] p0, n0, p1;
    genvar i;
    generate for (i = 0; i < 4; i = i + 1) begin : ddr
        reg rp0 = 0, rn0 = 0, sn0 = 0, rp1 = 0;
`ifdef SIM
        always @(negedge clk) sn0 <= in0[i];
        always @(posedge clk) begin rp0 <= in0[i]; rn0 <= sn0; rp1 <= in1[i]; end
`else
        // IDDR2 sans alignement (l'alignement C0 ne se place pas sur ces billes) : le front
        // descendant est repris par une bascule sur front descendant, puis ramené sur le montant.
        wire q0p, q0n;
        IDDR2 #(.DDR_ALIGNMENT("NONE")) d0 (.C0(clk), .C1(~clk), .CE(1'b1), .D(in0[i]),
                                           .R(1'b0), .S(1'b0), .Q0(q0p), .Q1(q0n));
        always @(negedge clk) sn0 <= q0n;
        always @(posedge clk) begin rp0 <= q0p; rn0 <= sn0; rp1 <= in1[i]; end
`endif
        assign p0[i] = rp0; assign n0[i] = rn0; assign p1[i] = rp1;
    end endgenerate
    wire rx_en = RXPHASE[1] ? ~tgl : tgl;
    wire [3:0] s0 = RXPHASE[0] ? n0 : p0;

    wire [47:0] mac;
    wire [31:0] st;
    wire [15:0] n_good, n_bad, n_lost, n_sent;
    wire rx_avail, rx_pop, tx_we, tx_send, tx_busy;
    wire [10:0] rx_len, tx_len;
    wire [9:0] tx_stamp;                 // horodatage au départ : {oui, indice du mot}
    wire [31:0] mtx; wire mtt;           // compteur du maître (bloc audio, c16)
    wire [31:0] rx_ts, rx_data, tx_data;
    wire [8:0] rx_addr, tx_addr;
    // Cases de 1 Ko : la plus longue trame de contrôle vue dans toutes les captures fait 560
    // octets ; 16 cases tiennent dans 8 blocs RAM au lieu de 16.
    eth_rxq #(.LW(8)) rxq (.clk(clk), .en(rx_en), .dv(s0[2]), .d(s0[1:0]), .mac(mac),
                 .n_good(n_good), .n_bad(n_bad), .n_lost(n_lost),
                 .cclk(clk16), .st(st), .avail(rx_avail), .len(rx_len), .ts(rx_ts),
                 .raddr(rx_addr), .rdata(rx_data), .pop(rx_pop));

    // Les lignes d'erreur et tout le port B ne servent qu'à des compteurs : ils gardent ces
    // billes en entrées sans tirage (elles servent de straps de configuration aux PHY).
    reg [7:0] ec0 = 0, ec1 = 0, dc1 = 0, xc1 = 0;
    reg e0 = 0, e1 = 0, d1 = 0;
    reg [1:0] x1 = 0;
    always @(posedge clk) if (tgl) begin
        e0 <= p0[3]; e1 <= p1[3]; d1 <= p1[2]; x1 <= p1[1:0];
        if (p0[3] && !e0) ec0 <= ec0 + 1'b1;
        if (p1[3] && !e1) ec1 <= ec1 + 1'b1;
        if (p1[2] && !d1) dc1 <= dc1 + 1'b1;         // débuts de trame sur le port B
        if (p1[1:0] != x1) xc1 <= xc1 + 1'b1;
    end

    // ---------------------------------------------------------------- émission RMII
    wire a_hold, q_idle, q_txen, a_txen;
    wire [1:0] q_txd, a_txd;
    // Les sorties changent quand tgl vaut 1, donc sur le front descendant de l'horloge RMII :
    // 10 ns d'établissement et 10 ns de maintien côté PHY.
    eth_txq txq (.cclk(clk16), .we(tx_we), .waddr(tx_addr), .wdata(tx_data),
                 .send(tx_send), .len(tx_len), .stamp(tx_stamp), .busy(tx_busy), .mt(mtx), .mtt(mtt),
                 .clk(clk), .en(tgl), .hold(a_hold), .idle(q_idle),
                 .txen(q_txen), .txd(q_txd), .n_sent(n_sent));
    // Les paquets audio partent par le même port : l'émetteur audio retient la file du
    // processeur, attend qu'elle soit libre, puis émet. Une seule des deux sources parle à la fois.
    assign phy0_txen = q_txen | a_txen;
    assign phy0_txd = q_txd | a_txd;
    assign phy1_txen = 1'b0;
    assign phy1_txd = 2'b00;

    // ---------------------------------------------------------------- MDIO
    wire mdo, mdoe, mdi;
    wire [255:0] regs;
    wire [7:0] rounds;
    assign phymdio = mdoe ? mdo : 1'bz;
    assign mdi = phymdio;
    mdio_poll mp (.clk(clk), .mdc(phymdc), .mdo(mdo), .mdoe(mdoe), .mdi(mdi),
                  .regs(regs), .rounds(rounds));

    // Lien de chaque port, d'après le registre 1 du PHY, ramené à 16 MHz.
    reg [1:0] lk0 = 0, lk1 = 0;
    always @(posedge clk16) begin lk0 <= {lk0[0], regs[16*1 + 2]}; lk1 <= {lk1[0], regs[16*9 + 2]}; end
    wire link0 = lk0[1], link1 = lk1[1];

    // ---------------------------------------------------------------- bus du MCU
    wire [127:0] cdbg;                                   // mots d'état du firmware
    wire [383:0] adc_v;
    wire [191:0] aud_dac;
    wire adc_new;
    wire [15:0] adda_frames;
    wire [255:0] jregs;
    wire [31:0] j0 = jregs[31:0];
    wire mcu_run;                                        // écrit par le firmware (soc, registre 0x58)
    // Horloge des convertisseurs présente : une trame TDM au moins toutes les 100 µs.
    reg [10:0] aw = 11'h7FF;
    always @(posedge clk16) if (adc_new) aw <= 0; else if (aw != 11'h7FF) aw <= aw + 1'b1;
    wire adda_alive = aw < 11'd1600;
    // Bit 31 du registre 0x0F (« fonctionnement normal ») : le MCU lève MUTEOFF (PB10) 0,9 s
    // après son passage à 1 et réinitialise les convertisseurs ; il coupe la sortie dès qu'il
    // retombe. Il ne vaut donc 1 que si l'horloge des convertisseurs tourne et que le firmware le
    // demande (il le fait tomber pendant un changement de fréquence). j0[17] le force à 1.
    // Bits 3:0 : motifs des LED, écrits par le firmware (registre 0x60), avec la sécurité du
    // bit « sans lien » dans mcu_bus (une perte de lien reste toujours visible du MCU).
    wire [3:0] led;
    wire miso, miso_oe;
    wire [31:0] r0e, r0b, last_addr, last_data, last_raddr, last_rval;
    wire [15:0] r0e_n;
    wire [15:0] wcount, rcount, nframes, nbad, nspi;
    wire mb_we, mb_go, mb_full;
    wire [3:0] mb_a;
    wire [31:0] mb_wd;
    wire [15:0] mb_acks, mb_reads;
    mcu_bus #(.VERSION(32'h80030002)) mb (.clk(clk16), .sck(spi_clk), .sel0_n(sel0_n), .sel1_n(sel1_n), .mosi(spi_mosi),
                .miso(miso), .miso_oe(miso_oe), .run((mcu_run & adda_alive) | j0[17]), .link({link1, link0}),
                .led(led), .r0e(r0e), .r0b(r0b), .r0e_n(r0e_n),
                .last_addr(last_addr), .last_data(last_data), .last_raddr(last_raddr),
                .last_rval(last_rval), .wcount(wcount), .rcount(rcount), .nframes(nframes),
                .nbad(nbad), .nspi(nspi), .minlo(), .minhi(), .fptr(), .wptr(), .sptr(),
                .fra(7'd0), .frd(), .wra(6'd0), .wrd(), .sra(8'd0), .srd(),
                .mb_we(mb_we), .mb_a(mb_a), .mb_wd(mb_wd), .mb_go(mb_go),
                .mb_full(mb_full), .mb_acks(mb_acks), .mb_reads(mb_reads));
    assign spi_miso = miso_oe ? miso : 1'bz;

    // ---------------------------------------------------------------- PLL audio
    // Port de configuration : quand le MCU parle sur son bus des périphériques (SEL1) avec le
    // registre 0x0B à 2, il s'adresse à la PLL. Ses lignes lui sont alors reliées telles quelles ;
    // hors sélection, horloge et donnée restent à 0 (la PLL ne voit pas le trafic du bus de registres).
    wire pll_sel = ~sel1_n & (r0b[2:0] == 3'd2);
    assign pll_cs_n = ~pll_sel;
    assign pll_sck = pll_sel & spi_clk;
    assign pll_din = pll_sel & spi_mosi;

    // ---------------------------------------------------------------- cartes filles
    // Le MCU les commande par son USART2 (émission seule) : recopie combinatoire vers les deux
    // connecteurs. Le MCU n'écoute pas leurs retours ; ils lui sont rendus quand même (ET, ligne
    // au repos à 1), et les deux billes restent des entrées avec tirage vers le haut (UCF).
    assign ado_tx = u2tx_mcu;
    assign da_tx = u2tx_mcu;
    assign u2rx_mcu = ado_rx & da_rx;
    // Resets des microcontrôleurs des cartes : relâchés quand le MCU pose le bit 28 de 0x0E, qu'il
    // pose 250 ms avant ses trames d'initialisation. j0[9:8] = 1 : forcés relâchés, 2 ou 3 : tenus.
    reg arst_q = 0;
    always @(posedge clk16) arst_q <= (j0[9:8] == 2'd0) ? r0e[28] : (j0[9:8] == 2'd1);
    assign ad_reset = arst_q;
    assign da_reset = arst_q;
    wire adda_rst_n = arst_q;

    wire wclk, pll_clk;
    wire [23:0] trim;
    wire [1:0] clkctl;
    wire [31:0] pll_m;
    assign pll_in = wclk;
`ifdef SIM
    assign pll_clk = pll_out;
`else
    wire pll_i;
    IBUF ibp (.I(pll_out), .O(pll_i));
    BUFG bgp (.I(pll_i), .O(pll_clk));
`endif
    pll_mon #(.GATE(GATE)) pm (.clk(clk16), .pll_out(pll_clk), .wclk(wclk), .mon(pll_m));

    // Console du MCU : sorties lues sur T11, question posée sur R11 (gain_watch.v). R11 ne va qu'à une
    // entrée du MCU et à un connecteur de mise au point.
    // P11 : trames du MCU vers les cartes filles (38 400 bauds).
    wire cap, drck, sel, shift, tdi, tdo;  // BSCAN, chaîne USER1 (plus bas)
    wire [13:0] x;                       // indice du bit de journal demandé par JTAG
    wire [13:0] xn = x + 1'b1;          // bit suivant : adresse de la console (lecture synchrone)
    wire [8:0] u0ptr; wire [7:0] ferr0, u0rd;
    wire u0stb, u2stb; wire [7:0] u0d, u2d;
    uart_log #(.DIV(UDIV)) ul0 (.clk(clk16), .rx(u1tx), .ptr(u0ptr), .ferr(ferr0), .ra(x[10:3]), .rd(u0rd),
                  .stb(u0stb), .d(u0d));
    wire [8:0] u2ptr; wire [7:0] ferr2, u2rd;
    uart_log #(.DIV(UDIV)) ul2 (.clk(clk16), .rx(u2tx_mcu), .ptr(u2ptr), .ferr(ferr2), .ra(x[10:3]), .rd(u2rd),
                  .stb(u2stb), .d(u2d));

    // Réglages des 16 préamplis tels que le MCU les tient (trames de P11, ou sa console).
    wire pg_ask, pg_dump;
    wire [15:0] pg_known;
    wire [7:0] pg_frames, pg_rd;
    wire [3:0] pg_ra;
    gain_watch #(.DIV(UDIV)) gw (.clk(clk16), .p_stb(u2stb), .p_d(u2d), .c_stb(u0stb), .c_d(u0d), .ask(pg_ask), .tx(u1rx),
                   .known(pg_known), .frames(pg_frames), .dump(pg_dump), .ra(pg_ra), .rd(pg_rd));

    // ---------------------------------------------------------------- Device DNA
    // Lu une fois au démarrage ; le firmware en tire l'adresse MAC (docs/developer/firmware-architecture.md).
    wire [56:0] dna;
    wire dna_done;
`ifdef SIM
`ifndef SIM_DNA
`define SIM_DNA 57'h0123456789abcde
`endif
`ifndef SIM_DNA_ABSENT
`define SIM_DNA_ABSENT 0
`endif
    dna_read #(.SIM_DNA(`SIM_DNA), .SIM_ABSENT(`SIM_DNA_ABSENT)) dr (.clk(clk16), .dna(dna), .done(dna_done));
`else
    dna_read dr (.clk(clk16), .dna(dna), .done(dna_done));
`endif

    // ---------------------------------------------------------------- processeur
    wire tick, aud_we, aud_re;
    wire [4:0] aud_a;
    wire [31:0] aud_wd, aud_rd;
    wire trap;
    wire [15:0] con_count;
    wire [7:0] con_rd;
    wire [7:0] fmeter;
    soc cpu (.clk(clk16), .resetn(resetn), .trap(trap),
             .rx_avail(rx_avail), .rx_len(rx_len), .rx_ts(rx_ts),
             .rx_addr(rx_addr), .rx_data(rx_data), .rx_pop(rx_pop),
             .tx_we(tx_we), .tx_addr(tx_addr), .tx_data(tx_data),
             .tx_send(tx_send), .tx_len(tx_len), .tx_stamp(tx_stamp), .tx_busy(tx_busy),
             .mac(mac), .st(st), .link({link1, link0}), .counters({n_lost, n_good}),
             .wclk(wclk), .trim(trim), .clkctl(clkctl), .pll_mon(pll_m),
             .tick_o(tick), .aud_we(aud_we), .aud_re(aud_re), .aud_a(aud_a), .aud_wd(aud_wd), .aud_rd(aud_rd),
             .mb_we(mb_we), .mb_a(mb_a), .mb_wd(mb_wd), .mb_go(mb_go), .mb_full(mb_full),
             .mb_acks(mb_acks), .jregs(jregs), .adda_frames(adda_frames), .mcu_run(mcu_run),
             .mcu_r0e_n(r0e_n), .dna(dna), .dna_done(dna_done), .led(led),
             .mcu_r0e(r0e), .dbg(cdbg), .con_count(con_count), .con_clk(drck), .con_ra(xn[12:3]), .con_rd(con_rd),
             .fmeter(fmeter), .pg_ask(pg_ask), .pg_ra(pg_ra), .pg_rd(pg_rd),
             .pg_seen({pg_dump, pg_frames, pg_known}));

    // ---------------------------------------------------------------- VU-mètre de façade
    // Motif calculé par le firmware (R_FMETER) ; registre JTAG 3 : bits 7:0 motif forcé, bit 8
    // forçage, bit 9 polarité inversée, bit 10 ordre Q0 <-> Q7 (rtl/front_meter.v).
    front_meter fm (.clk(clk16), .pattern(fmeter), .ctl(jregs[96 +: 11]),
                    .sdo(met_sdo), .sck(met_sck), .cs(met_cs));

    // ---------------------------------------------------------------- audio
    // Convertisseurs. j0[12] : boucle locale ADC -> DAC ; j0[13] : carré de 1 kHz à -20 dB sur
    // les 8 sorties (essai sans réseau) ; j0[6:5] : rapport de la PLL forcé (adda.v).
    reg [5:0] sq = 0;
    reg tick_d = 0, adc_new_d = 0;
    always @(posedge clk16) begin
        tick_d <= tick; adc_new_d <= adc_new;
        if (adc_new) sq <= (sq == 6'd47) ? 6'd0 : sq + 1'b1;
    end
    wire [23:0] sqv = (sq < 6'd24) ? 24'h0CCCCC : 24'hF33334;
    wire [191:0] dac_v = j0[12] ? adc_v[191:0] : j0[13] ? {8{sqv}} : aud_dac;
    // Entrées dans l'ordre du S16, remises en ordre par adda.v : ligne B6 (IN 1 dans le créneau 7,
    // IN 8 dans le créneau 0, relevé sur un S16) puis ligne A6 (IN 9 à 16, même disposition).
    // Sorties : même disposition, OUT 1 dans le créneau 7 (relevé sur un S16, adda.v).
    wire div4;
    adda ad (.aclk(pll_clk), .cfg(j0[7:0]), .wclk(wclk),
             .adc_mclk(adc_mclk), .adc_bclk(adc_bclk), .adc_fs(adc_fs), .din({adc_d0, adc_d1}),
             .dac_mclk(dac_mclk), .dac_bclk(dac_bclk), .dac_fs(dac_fs), .dac_d0(dac_d0), .div4(div4),
             .c16(clk16), .adc(adc_v), .adc_new(adc_new), .dac(dac_v),
             .dac_upd(j0[12] ? adc_new_d : j0[13] ? adc_new_d : tick_d), .frames(adda_frames));

    audio au (.c16(clk16), .tick(tick), .st(st),
              .reg_we(aud_we), .reg_re(aud_re), .reg_a(aud_a), .reg_wd(aud_wd), .reg_rd(aud_rd),
              .adc(adc_v), .dac(aud_dac),
              .clk(clk), .rx_en(rx_en), .rx_dv(s0[2]), .rx_d(s0[1:0]), .mac(mac),
              .tx_en(tgl), .txq_idle(q_idle), .tx_hold(a_hold), .txen(a_txen), .txd(a_txd),
              .mtx(mtx), .mtt(mtt));

    // ---------------------------------------------------------------- état relu par JTAG
    wire [HDR-1:0] dbg = {
        pll_m,                                                       // [1023:992]
        trim,                                                        // [991:968]
        xc1, dc1, ec1, ec0,                                          // [967:936]
        8'h0, ferr0, 16'h0, 7'h0, u0ptr,                             // [935:888]
        nspi, nbad, nframes, rcount, wcount,                         // [887:808]
        last_rval, last_raddr, last_data, last_addr, r0b, r0e,       // [807:616]
        regs,                                                        // [615:360]
        n_sent, n_lost, n_bad, n_good,                               // [359:296]
        mac,                                                         // [295:248]
        st,                                                          // [247:216]
        cdbg,                                                        // [215:88]
        con_count,                                                   // [87:72]
        rounds,                                                      // [71:64]
        mb_acks[7:0], adda_frames[7:0], mb_full, adda_rst_n, div4, mb_reads[2:0],     // div4 : bit 45
        clkctl, trap, link1, link0, phy1_dv, phy0_dv, n_phyrst, locked, resetn,   // [63:32]
        MAGIC };                                                     // [31:0]

    // Chaîne USER1 : HDR bits d'état (photographiés à la capture), puis les journaux lus
    // directement en mémoire : console du firmware (1024 caractères), lignes série T11 et P11 (256
    // caractères chacune ; 256 octets à zéro entre les deux, place de R11 avant qu'elle soit une sortie). Bit de poids faible en premier.
    reg [34:0] jsr = 0;                  // chaîne USER2, voir plus bas
`ifdef SIM
    assign sim_dbg = dbg;
    assign drck = sim_drck; assign shift = sim_shift; assign tdi = 1'b0; assign sim_tdo = tdo;
`else
    wire drck2, sel2, upd;
    BSCAN_SPARTAN3A bs (.CAPTURE(cap), .DRCK1(drck), .DRCK2(drck2), .SEL1(sel), .SEL2(sel2),
                        .SHIFT(shift), .TDI(tdi), .UPDATE(upd), .TDO1(tdo), .TDO2(jsr[0]));
`endif

    // Chaîne USER2 (écriture) : 35 bits {adresse[2:0], valeur[31:0]}, bit de poids faible en
    // premier ; la valeur est recopiée dans le registre jregs[adresse] à la mise à jour.
    // Registre 0 : réglages des convertisseurs (1 au départ : MSB un BCLK après FS) ; 1 et 2 :
    // lus par le firmware (commande de préampli, signal de test vers le réseau) ; 3 : VU-mètre de
    // façade (polarité, ordre, motif forcé) ; voir tools/diagnostics/sd8_poke.py.
    reg [34:0] jhold = 0;
    reg jt = 0;
`ifdef SIM
    wire drck2 = 1'b0, sel2 = 1'b0, upd = 1'b0;
`endif
    always @(posedge drck2) if (shift) jsr <= {tdi, jsr[34:1]};
    always @(posedge upd) if (sel2) begin jhold <= jsr; jt <= ~jt; end
    reg [2:0] jts = 0;
    // seuls les registres 0 à 3 sont écrits, les autres restent à 0 (élagués)
    // Registre 0 = 3 : ADC lu au milieu du créneau (bit 1). La lecture en fin de créneau (ancien
    // défaut, 1) donnait des bits faux selon le signal sur le CS5368 du SD8 (mesuré le 2026-12-20 :
    // cohérence 0,70 au bruit rose contre 0,99 au milieu) ; même convertisseur sur le S16.
    reg [255:0] jr = {224'h0, 32'h00000003};
    integer jk;
    always @(posedge clk16) begin
        jts <= {jts[1:0], jt};
        if (jts[2] != jts[1]) for (jk = 0; jk < 4; jk = jk + 1) if (jhold[34:32] == jk) jr[32*jk +: 32] <= jhold[31:0];
    end
    assign jregs = jr;
    reg [HDR-1:0] sr = 0;
    reg [13:0] bc = 0;                   // bits déjà sortis
    always @(posedge drck)
        if (!shift) begin sr <= dbg; bc <= 0; end
        else begin sr <= {tdi, sr[HDR-1:1]}; if (bc != 14'h3FFF) bc <= bc + 1'b1; end
    assign x = bc - HDR;
    reg lb;
    always @* casez (x[13:11])
        3'b0??: lb = con_rd[x[2:0]];
        3'b100: lb = u0rd[x[2:0]];
        3'b110: lb = u2rd[x[2:0]];
        default: lb = 1'b0;
    endcase
    assign tdo = (bc < HDR) ? sr[0] : lb;
endmodule
