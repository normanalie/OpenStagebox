`timescale 1ns/1ps
// Banc de la liaison TDM avec les convertisseurs du S16 (rtl/audio/adda.v).
// Modèles d'après les fiches techniques : le CS5368 sort sa donnée au front descendant de BCLK,
// MSB de la voie 1 un BCLK après la montée de FS ; le CS4385 lit au front montant, même trame.
// L'ADC simulé (horloges ADC) sort une rampe différente par voie et par ligne de données (deux
// lignes, comme les deux CS5368 du S16) ; le DAC simulé (horloges DAC)
// reconstitue ce qu'il reçoit.
// Contrôles, la sortie de la PLL valant 1024 x Fs puis 512 x Fs (word clock à 48 kHz) :
//  - rapport détecté (div4), une trame par échantillon (48 trames par milliseconde) ;
//  - MCLK = BCLK, horloges ADC et DAC identiques ;
//  - l'ADC relu côté 16 MHz égale ce que le modèle a émis, voie k d'une ligne = créneau 7 - k
//    (ordre des entrées du S16 : IN 1 dans le dernier créneau) ; le DAC reçoit ce que le domaine
//    16 MHz a fourni ; lecture en fin et au milieu du créneau ; choix forcé par cfg[6:5].
// Imprime OK ou FAUX.
module tb_adda;
    real half = 10.1725;                                   // 49,152 MHz : 1024 x 48 kHz
    reg aclk = 0; always #(half) aclk = ~aclk;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg wclk = 0; always #10416.667 wclk = ~wclk;          // 48 kHz
    reg [7:0] cfg = 8'h01;
    wire amclk, abclk, afs, dmclk, dbclk, dfs, dout, div4; reg [1:0] din = 0;
    wire [383:0] adc; wire adc_new; reg [191:0] dac = 0; reg dac_upd = 0; wire [15:0] frames;
    adda dut (.aclk(aclk), .cfg(cfg), .wclk(wclk),
              .adc_mclk(amclk), .adc_bclk(abclk), .adc_fs(afs), .din(din),
              .dac_mclk(dmclk), .dac_bclk(dbclk), .dac_fs(dfs), .dac_d0(dout), .div4(div4),
              .c16(c16), .adc(adc), .adc_new(adc_new), .dac(dac), .dac_upd(dac_upd), .frames(frames));

    // horloges : MCLK = BCLK, jeux ADC et DAC identiques
    integer nclk = 0;
    always @(amclk or abclk or afs or dmclk or dbclk or dfs) #0.001
        if (amclk !== abclk || dmclk !== dbclk || amclk !== dmclk || afs !== dfs) nclk = nclk + 1;

    wire #5 fs_d = afs;                  // FS et donnée DAC vus 5 ns plus tard (trajet sur la carte)
    wire #5 dfs_d = dfs;
    wire #5 dout_d = dout;
    // ---- modèle d'ADC : compteur de bits remis à zéro par FS vu au front montant
    integer abit = 300, aframe = 0, k;
    reg [383:0] asent = 0, alast = 0;
    reg [255:0] ash = 0, ash1 = 0;
    function [191:0] ramp(input integer f);
        integer c; begin for (c = 0; c < 8; c = c + 1) ramp[24*c +: 24] = (f * 4099 + c * 1000003 + 24'h800001) & 24'hFFFFFF; end
    endfunction
    // créneau c de la ligne = voie 7 - c attendue
    function [255:0] pk(input [191:0] d);
        integer c; begin pk = 0; for (c = 0; c < 8; c = c + 1) pk[255 - 32*c -: 24] = d[24*(7-c) +: 24]; end
    endfunction
    always @(posedge abclk) begin
        if (fs_d) begin
            abit = 0; aframe = aframe + 1; alast = asent; asent = {ramp(aframe + 100000), ramp(aframe)};
            ash = pk(asent[191:0]); ash1 = pk(asent[383:192]);
        end
        else abit = abit + 1;
    end
    always @(negedge abclk) #15 din = (abit < 256) ? {ash1[255 - abit], ash[255 - abit]} : 2'b0;

    // ---- modèle de DAC
    integer dbit = 300; reg [255:0] dsh = 0; reg [191:0] drx = 0;
    always @(posedge dbclk) begin
        if (dfs_d) begin
            if (dbit == 255) for (k = 0; k < 8; k = k + 1) drx[24*(7 - k) +: 24] = dsh[255 - 32*k -: 24];   // créneau k = voie 7 - k
            dbit = 0;
        end else if (dbit < 255) begin dsh[255 - dbit] = dout_d; dbit = dbit + 1; end
    end

    // ---- domaine 16 MHz : chaque trame ADC reçue est renvoyée au DAC, complémentée
    integer nok = 0, nbad = 0, dok = 0, dbad = 0, nfs = 0;
    always @(posedge c16) begin
        dac_upd <= 0;
        if (adc_new) begin
            if (adc == asent || adc == alast) nok = nok + 1; else nbad = nbad + 1;
            dac <= ~adc[191:0] ^ adc[383:192]; dac_upd <= 1;
        end
    end
    reg [191:0] hist [0:7]; integer hi = 0;
    always @(posedge c16) if (adc_new) begin hist[hi % 8] = ~adc[191:0] ^ adc[383:192]; hi = hi + 1; end
    always @(posedge dbclk) if (dfs_d && dbit == 255 && hi > 4) begin
        if (drx == hist[(hi - 1) % 8] || drx == hist[(hi - 2) % 8] || drx == hist[(hi - 3) % 8]) dok = dok + 1;
        else dbad = dbad + 1;
    end
    always @(posedge afs) nfs = nfs + 1;

    task clear; begin nok = 0; nbad = 0; dok = 0; dbad = 0; nfs = 0; nclk = 0; end endtask
    integer pass = 0, want = 0;
    task check(input [8*32-1:0] name, input exp4, input integer minok, input integer maxbad);
        begin
            want = want + 1;
            $display("%0s : div4 %0d, %0d trames en 2 ms ; ADC %0d bonnes, %0d fausses ; DAC %0d bonnes, %0d fausses ; horloges %0d écarts",
                     name, div4, nfs, nok, nbad, dok, dbad, nclk);
            if (div4 == exp4 && nfs >= 95 && nfs <= 97 && nok >= minok && nbad <= maxbad && dok >= minok && dbad <= maxbad && nclk == 0)
                pass = pass + 1;
        end
    endtask
    initial begin
        #1000000 clear; #2000000;
        check("1024 x Fs, fin du slot", 1, 80, 0);
        cfg = 8'h03; #200000 clear; #2000000;
        check("1024 x Fs, milieu du slot", 1, 80, 0);
        cfg = 8'h01; half = 20.345;                        // 24,576 MHz : 512 x 48 kHz
        #1000000 clear; #2000000;
        check("512 x Fs, fin du slot", 0, 80, 0);
        cfg = 8'h03; #200000 clear; #2000000;
        check("512 x Fs, milieu du slot", 0, 80, 0);
        // choix forcé : aclk / 4 sur une PLL à 512 x Fs donne 24 kHz
        cfg = 8'h61; #200000 clear; #2000000;
        want = want + 1;
        $display("forcé aclk / 4 à 512 x Fs : div4 %0d, %0d trames en 2 ms", div4, nfs);
        if (div4 == 1 && nfs >= 47 && nfs <= 49) pass = pass + 1;
        cfg = 8'h01; #1000000;
        want = want + 1;
        if (div4 == 0) pass = pass + 1; else $display("retour au choix mesuré : div4 %0d", div4);
        if (pass == want) $display("OK"); else $display("FAUX");
        $finish;
    end
endmodule
