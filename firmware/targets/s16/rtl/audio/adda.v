// Liaison série avec les convertisseurs du S16 : deux CS5368 (ADC, une ligne de données de 8 voies
// chacun) et CS4385 (DAC, 8 voies), tous esclaves, format TDM, même trame que sur le SD8.
//
// Différences avec la cible SD8 :
//  - deux jeux d'horloges, ADC (MCLK, BCLK, FS) et DAC (MCLK, BCLK, FS), mêmes signaux, chacun
//    sorti par ses propres bascules d'IOB ; MCLK = BCLK = 256 x Fs ;
//  - la sortie de la PLL (aclk) vaut 1024 x Fs quand le MCU programme la PLL en synthèse interne
//    (49,152 MHz à 48 kHz, mesuré sur un S16), 512 x Fs quand il la programme en esclave du word
//    clock (comme sur le SD8). Toute la logique avance sur une validation d'horloge `en` : un front
//    d'aclk sur deux à 1024 x Fs, chaque front à 512 x Fs ; la liaison tourne donc au même rythme
//    que sur le SD8 (BCLK = aclk / 4 ou aclk / 2). Le rapport est mesuré en continu : nombre de
//    fronts d'aclk entre deux fronts montants du word clock (`wclk`), 4 périodes concordantes de
//    suite pour changer. cfg[6] = 1 force le choix : cfg[5] = 1 pour aclk / 4, 0 pour aclk / 2.
//
// Trame : 8 créneaux de 32 bits, MSB en tête, 24 bits utiles cadrés à gauche. Le MSB du créneau 0
// arrive un BCLK après la montée de FS (cfg[0] = 1, fiches techniques) ou en même temps (cfg[0] = 0).
// Le FPGA change FS et la donnée du DAC sur le front descendant de BCLK ; il lit l'ADC à la fin
// du créneau (juste avant le front descendant suivant), ou au milieu si cfg[1].
//
// The two ADC data lines share the ADC clocks and are read on the same edges. Line i fills
// adc[192*i +: 192] in S16 input order: on both lines the first input of the board is in the
// last slot (IN 1 = line 0 slot 7, IN 8 = line 0 slot 0, IN 9 = line 1 slot 7; seen on an S16),
// so channel k of a line (adc[192*i + 24*k +: 24]) is its slot 7 - k.
//
// Échange avec le domaine 16 MHz : à chaque fin de trame les 16 échantillons de l'ADC sont
// photographiés et signalés par une bascule ; le domaine 16 MHz signale de même chaque nouveau
// jeu de 8 échantillons pour le DAC, repris au début de la trame suivante.
module adda #(parameter DIV4 = 1)(       // choix au départ, avant la première mesure
    input aclk,                          // sortie de la PLL
    input [7:0] cfg,                     // réglages (domaine quelconque, quasi statiques)
    input wclk,                          // word clock fourni à la PLL (domaine 16 MHz)
    output adc_mclk, output adc_bclk, output adc_fs, input [1:0] din,
    output dac_mclk, output dac_bclk, output dac_fs, output dac_d0,
    output div4,                         // 1 : BCLK = aclk / 4 (quasi statique)
    // domaine 16 MHz
    input c16,
    output reg [383:0] adc = 0, output reg adc_new = 0,      // adc_new : un cycle de c16
    input [191:0] dac, input dac_upd,                         // dac_upd : un cycle de c16
    output reg [15:0] frames = 0);                            // trames vues (domaine c16)

    reg [7:0] cf1 = 8'h01, cf = 8'h01;
    always @(posedge aclk) begin cf1 <= cfg; cf <= cf1; end

    // ---------------------------------------------------------------- rapport aclk / word clock
    // Période du word clock en fronts d'aclk : 512 ou 1024 (à la gigue près, une période de 16 MHz,
    // soit 3 fronts d'aclk). Hors de 384 à 1535 (PLL non verrouillée, word clock arrêté), rien ne
    // change.
    reg [2:0] ws = 0;
    reg [11:0] pc = 0;
    reg vote = DIV4, auto4 = DIV4;
    reg [1:0] agree = 0;
    wire wrise = ws[2:1] == 2'b01;
    wire big = pc >= 12'd768;
    always @(posedge aclk) begin
        ws <= {ws[1:0], wclk};
        if (wrise) begin
            pc <= 0;
            if (pc >= 12'd384 && pc < 12'd1536) begin
                if (big != vote) begin vote <= big; agree <= 0; end
                else if (agree != 2'd3) agree <= agree + 1'b1;
                else auto4 <= vote;
            end
        end else if (pc != 12'hFFF) pc <= pc + 1'b1;
    end
    assign div4 = cf[6] ? cf[5] : auto4;

    reg en = 1;                          // front d'aclk utile
    always @(posedge aclk) en <= div4 ? ~en : 1'b1;

    // ---------------------------------------------------------------- trame
    reg ph = 0;                          // niveau de BCLK
    reg [7:0] n = 0;                     // créneau de bit en cours (0 = FS)
    wire [7:0] nn = n + 1'b1;
    reg [255:0] dsh = 0, ash = 0, ash1 = 0;   // trames DAC (sortante) et ADC (entrantes), MSB en tête
    reg [191:0] dbuf = 0;                // prochaine trame du DAC
    reg [383:0] aframe = 0;              // dernières trames complètes des deux lignes de l'ADC
    reg [2:0] ut = 0;                    // bascule « nouveau DAC » resynchronisée
    reg dt = 0;                          // bascule venant de c16
    reg at = 0;                          // bascule « trame ADC prête » vers c16
    (* IOB = "TRUE" *) reg di = 0;       // ADC, ligne 0, repris à chaque front utile
    (* IOB = "TRUE" *) reg di1 = 0;      // ADC, ligne 1
    (* IOB = "TRUE" *) reg a_mclk = 0;
    (* IOB = "TRUE" *) reg a_bclk = 0;
    (* IOB = "TRUE" *) reg a_fs = 0;
    (* IOB = "TRUE" *) reg d_mclk = 0;
    (* IOB = "TRUE" *) reg d_bclk = 0;
    (* IOB = "TRUE" *) reg d_fs = 0;
    (* IOB = "TRUE" *) reg dout = 0;

    // 8 voies de 24 bits rangées en créneaux de 32 bits, voie 7 en tête : comme pour les entrées,
    // la sortie k + 1 du S16 est dans le créneau 7 - k (relevé sur un S16 le 2026-12-21 : la voie 1
    // du réseau, placée dans le créneau 1, sortait sur OUT 7).
    wire [255:0] dpk = {dbuf[191:168], 8'h0, dbuf[167:144], 8'h0, dbuf[143:120], 8'h0, dbuf[119:96], 8'h0,
                        dbuf[95:72], 8'h0, dbuf[71:48], 8'h0, dbuf[47:24], 8'h0, dbuf[23:0], 8'h0};
    // Un bit d'ADC est rangé une fois par créneau : en fin de créneau (lu au front descendant de
    // BCLK, rangé au front utile suivant, créneau n - 1), ou au milieu (rangé au front
    // descendant, créneau n). La trame est complète quand le bit de rang 255 est rangé.
    wire mid = cf[1];
    wire store = mid ? ph : !ph;
    wire [7:0] slot = mid ? n : n - 1'b1;
    wire last = slot == (cf[0] ? 8'd0 : 8'd255);
    wire [255:0] nash = {ash[254:0], di}, nash1 = {ash1[254:0], di1};
    // slot 0 (first received, nash[255:232]) in the high bits: channel k = slot 7 - k
    wire [191:0] nfr = {nash[255:232], nash[223:200], nash[191:168], nash[159:136],
                        nash[127:104], nash[95:72], nash[63:40], nash[31:8]};
    wire [191:0] nfr1 = {nash1[255:232], nash1[223:200], nash1[191:168], nash1[159:136],
                         nash1[127:104], nash1[95:72], nash1[63:40], nash1[31:8]};
    always @(posedge aclk) begin
        ut <= {ut[1:0], dt};
        if (ut[2] != ut[1]) dbuf <= dac;
        if (en) begin
            ph <= ~ph;
            a_mclk <= ~ph; a_bclk <= ~ph; d_mclk <= ~ph; d_bclk <= ~ph;
            di <= din[0]; di1 <= din[1];
            if (store) begin
                ash <= nash; ash1 <= nash1;
                if (last) begin aframe <= {nfr1, nfr}; at <= ~at; end
            end
            if (ph) begin                // front descendant de BCLK : créneau suivant
                n <= nn;
                a_fs <= (nn == 8'd0); d_fs <= (nn == 8'd0);
                if (nn == 8'd0) begin
                    if (cf[0]) begin dout <= 1'b0; dsh <= dpk; end
                    else begin dout <= dpk[255]; dsh <= {dpk[254:0], 1'b0}; end
                end else begin
                    dout <= dsh[255]; dsh <= {dsh[254:0], 1'b0};
                end
            end
        end
    end
    assign adc_mclk = a_mclk; assign adc_bclk = a_bclk; assign adc_fs = a_fs;
    assign dac_mclk = d_mclk; assign dac_bclk = d_bclk; assign dac_fs = d_fs;
    assign dac_d0 = dout;

    // ---------------------------------------------------------------- domaine 16 MHz
    reg [2:0] as = 0;
    always @(posedge c16) begin
        as <= {as[1:0], at};
        adc_new <= 0;
        if (as[2] != as[1]) begin adc <= aframe; adc_new <= 1; frames <= frames + 1'b1; end
        if (dac_upd) dt <= ~dt;
    end
endmodule
