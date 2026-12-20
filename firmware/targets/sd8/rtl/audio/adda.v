// Liaison série avec les convertisseurs de la carte ADDA : CS5368 (ADC, 8 voies) et CS4385
// (DAC, 8 voies), tous deux esclaves, format TDM (docs/hardware/behringer/sd8/audio-converters-and-preamps.md).
//
// Horloges, tirées de la sortie de la PLL CS2000 (aclk = 512 x Fs, 24,576 MHz à 48 kHz) :
//  - BCLK = aclk / 2 = 256 x Fs ; MCLK = BCLK (256 x Fs, ce qu'impose la valeur 0x8B que le MCU
//    écrit dans le CS5368), ou aclk si cfg[4] (512 x Fs, essai) ;
//  - FS : une période de BCLK à 1 au début de chaque trame de 256 BCLK.
// Trame : 8 créneaux de 32 bits, MSB en tête, 24 bits utiles cadrés à gauche. Le MSB de la voie 1
// arrive un BCLK après la montée de FS (cfg[0] = 1, fiches techniques) ou en même temps (cfg[0] = 0).
// Le FPGA change FS et la donnée du DAC sur le front descendant de BCLK ; il lit l'ADC à la fin
// du créneau (juste avant le front descendant suivant), ou au milieu si cfg[1].
// Mid-slot sampling (cfg[1]) is the start-up setting: on the tested SD8, sampling at the end of
// the slot falls on the ADC data transition and misreads bits depending on the signal (pink-noise
// coherence 0.70 instead of 0.99). The end-of-slot mode stays available for diagnosis.
//
// Échange avec le domaine 16 MHz : à chaque fin de trame les 8 échantillons de l'ADC sont
// photographiés et signalés par une bascule ; le domaine 16 MHz signale de même chaque nouveau
// jeu de 8 échantillons pour le DAC, repris au début de la trame suivante. Comme la PLL est
// asservie au word clock, il y a exactement une trame par échantillon ; sinon un échantillon est
// répété ou perdu de temps en temps, sans autre effet.
module adda(
    input aclk,                          // sortie de la PLL
    input [7:0] cfg,                     // réglages (domaine quelconque, quasi statiques)
    output mclk, output reg bclk = 0, output reg fs = 0, output reg dout = 0, input din,
    // domaine 16 MHz
    input c16,
    output reg [191:0] adc = 0, output reg adc_new = 0,      // adc_new : un cycle de c16
    input [191:0] dac, input dac_upd,                         // dac_upd : un cycle de c16
    output reg [15:0] frames = 0);                            // trames vues (domaine c16)

    reg [7:0] cf1 = 8'h03, cf = 8'h03;
    always @(posedge aclk) begin cf1 <= cfg; cf <= cf1; end

    reg [7:0] n = 0;                     // créneau de bit en cours (0 = FS)
    wire [7:0] nn = n + 1'b1;
    reg [255:0] dsh = 0, ash = 0;        // trames DAC (sortante) et ADC (entrante), MSB en tête
    reg [191:0] dbuf = 0;                // prochaine trame du DAC
    reg [191:0] aframe = 0;              // dernière trame complète de l'ADC
    reg [2:0] ut = 0;                    // bascule « nouveau DAC » resynchronisée
    reg dt = 0;                          // bascule venant de c16
    reg at = 0;                          // bascule « trame ADC prête » vers c16
    (* IOB = "TRUE" *) reg di = 0;       // ADC, repris à chaque front d'aclk

    // 8 voies de 24 bits rangées en créneaux de 32 bits, voie 0 en tête (concaténations
    // explicites : XST 14.7 synthétise mal les sélections partielles dans une fonction).
    wire [255:0] dpk = {dbuf[23:0], 8'h0, dbuf[47:24], 8'h0, dbuf[71:48], 8'h0, dbuf[95:72], 8'h0,
                        dbuf[119:96], 8'h0, dbuf[143:120], 8'h0, dbuf[167:144], 8'h0, dbuf[191:168], 8'h0};
    // Un bit d'ADC est rangé une fois par créneau : en fin de créneau (lu au front descendant de
    // BCLK, rangé au front d'aclk suivant, créneau n - 1), ou au milieu (rangé au front
    // descendant, créneau n). La trame est complète quand le bit de rang 255 est rangé : créneau
    // 0 avec le retard d'un bit, 255 sans.
    wire mid = cf[1];
    wire store = mid ? bclk : !bclk;
    wire [7:0] slot = mid ? n : n - 1'b1;
    wire last = slot == (cf[0] ? 8'd0 : 8'd255);
    wire [255:0] nash = {ash[254:0], di};
    wire [191:0] nfr = {nash[31:8], nash[63:40], nash[95:72], nash[127:104],
                        nash[159:136], nash[191:168], nash[223:200], nash[255:232]};
    always @(posedge aclk) begin
        ut <= {ut[1:0], dt};
        if (ut[2] != ut[1]) dbuf <= dac;
        bclk <= ~bclk;
        di <= din;
        if (store) begin
            ash <= nash;
            if (last) begin aframe <= nfr; at <= ~at; end
        end
        if (bclk) begin                  // front descendant de BCLK : créneau suivant
            n <= nn;
            fs <= (nn == 8'd0);
            if (nn == 8'd0) begin
                if (cf[0]) begin dout <= 1'b0; dsh <= dpk; end
                else begin dout <= dpk[255]; dsh <= {dpk[254:0], 1'b0}; end
            end else begin
                dout <= dsh[255]; dsh <= {dsh[254:0], 1'b0};
            end
        end
    end

    // MCLK : copie de BCLK, ou aclk lui-même, sorti par une bascule DDR (pas d'horloge sur la
    // logique ordinaire).
    wire d0 = cf[4] ? 1'b1 : ~bclk;      // niveau de BCLK au prochain front montant d'aclk
    wire d1 = cf[4] ? 1'b0 : ~bclk;
`ifdef SIM
    reg mq = 0;
    always @(posedge aclk) mq <= d0;
    always @(negedge aclk) mq <= d1;
    assign mclk = mq;
`else
    ODDR2 #(.DDR_ALIGNMENT("NONE"), .SRTYPE("SYNC")) om (.Q(mclk), .C0(aclk), .C1(~aclk),
        .CE(1'b1), .D0(d0), .D1(d1), .R(1'b0), .S(1'b0));
`endif

    // ---------------------------------------------------------------- domaine 16 MHz
    reg [2:0] as = 0;
    always @(posedge c16) begin
        as <= {as[1:0], at};
        adc_new <= 0;
        if (as[2] != as[1]) begin adc <= aframe; adc_new <= 1; frames <= frames + 1'b1; end
        if (dac_upd) dt <= ~dt;
    end
endmodule
