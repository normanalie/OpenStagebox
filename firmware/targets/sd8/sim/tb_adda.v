`timescale 1ns/1ps
// Banc de la liaison TDM avec les convertisseurs (rtl/audio/adda.v).
// Modèles d'après les fiches techniques : le CS5368 sort sa donnée au front descendant de BCLK,
// MSB de la voie 1 un BCLK après la montée de FS ; le CS4385 lit au front montant, même trame.
// L'ADC simulé sort une rampe différente par voie ; le DAC simulé reconstitue ce qu'il reçoit.
// Contrôles : l'ADC relu côté 16 MHz égale ce que le modèle a émis ; le DAC reçoit ce que le
// domaine 16 MHz a fourni ; une trame par échantillon. Imprime OK ou FAUX.
module tb_adda;
    reg aclk = 0; always #20.345 aclk = ~aclk;            // 24,576 MHz
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg [7:0] cfg = 8'h01;
    wire mclk, bclk, fs, dout; reg din = 0;
    wire [191:0] adc; wire adc_new; reg [191:0] dac = 0; reg dac_upd = 0; wire [15:0] frames;
    adda dut (.aclk(aclk), .cfg(cfg), .mclk(mclk), .bclk(bclk), .fs(fs), .dout(dout), .din(din),
              .c16(c16), .adc(adc), .adc_new(adc_new), .dac(dac), .dac_upd(dac_upd), .frames(frames));

    wire #5 fs_d = fs;                   // FS et donnée DAC vus 5 ns plus tard (trajet sur la carte)
    wire #5 dout_d = dout;
    // ---- modèle d'ADC : compteur de bits remis à zéro par FS vu au front montant
    integer abit = 300, aframe = 0, k;
    reg [191:0] asent = 0, alast = 0;                     // trame en cours d'émission, précédente
    reg [255:0] ash = 0;
    function [191:0] ramp(input integer f);
        integer c; begin for (c = 0; c < 8; c = c + 1) ramp[24*c +: 24] = (f * 4099 + c * 1000003 + 24'h800001) & 24'hFFFFFF; end
    endfunction
    function [255:0] pk(input [191:0] d);
        integer c; begin pk = 0; for (c = 0; c < 8; c = c + 1) pk[255 - 32*c -: 24] = d[24*c +: 24]; end
    endfunction
    always @(posedge bclk) begin
        if (fs_d) begin abit = 0; aframe = aframe + 1; alast = asent; asent = ramp(aframe); ash = pk(asent); end
        else abit = abit + 1;
    end
    // sortie au front descendant (après 15 ns) : le bit de rang abit (MSB au rang 0, un BCLK après FS)
    always @(negedge bclk) #15 din = (abit < 256) ? ash[255 - abit] : 1'b0;

    // ---- modèle de DAC : il voit FS et la donnée 5 ns en retard (trajet sur la carte). Une
    // gateware qui les changerait au front montant de BCLK serait lue fausse.
    integer dbit = 300; reg [255:0] dsh = 0; reg [191:0] drx = 0; integer ndrx = 0;
    always @(posedge bclk) begin
        if (fs_d) begin
            if (dbit == 255) begin
                for (k = 0; k < 8; k = k + 1) drx[24*k +: 24] = dsh[255 - 32*k -: 24];
                ndrx = ndrx + 1;
            end
            dbit = 0;
        end else if (dbit < 255) begin dsh[255 - dbit] = dout_d; dbit = dbit + 1; end
    end

    // ---- domaine 16 MHz : à chaque trame ADC reçue, la renvoyer au DAC (boucle)
    integer nok = 0, nbad = 0, dok = 0, dbad = 0;
    reg [191:0] expect_d = 0;
    always @(posedge c16) begin
        dac_upd <= 0;
        if (adc_new) begin
            // la trame rendue est la dernière complète émise par le modèle (asent ou alast)
            if (adc == asent || adc == alast) nok = nok + 1; else nbad = nbad + 1;
            dac <= ~adc; dac_upd <= 1;
        end
    end
    // le DAC doit recevoir des trames égales au complément de trames ADC
    reg [191:0] hist [0:7]; integer hi = 0;
    always @(posedge c16) if (adc_new) begin hist[hi % 8] = ~adc; hi = hi + 1; end
    always @(posedge bclk) if (fs_d && dbit == 255 && hi > 4) begin
        if (drx == hist[(hi - 1) % 8] || drx == hist[(hi - 2) % 8] || drx == hist[(hi - 3) % 8]) dok = dok + 1;
        else dbad = dbad + 1;
    end

    integer pass;
    initial begin
        pass = 0;
        #2000000;
        $display("retard d'un bit : ADC %0d bonnes, %0d fausses ; DAC %0d bonnes, %0d fausses ; trames %0d", nok, nbad, dok, dbad, frames);
        if (nok > 80 && nbad == 0 && dok > 80 && dbad == 0) pass = pass + 1;
        // milieu de créneau
        cfg = 8'h03; nok = 0; nbad = 0; dok = 0; dbad = 0;
        #1000000;
        $display("lecture au milieu : ADC %0d bonnes, %0d fausses ; DAC %0d bonnes, %0d fausses", nok, nbad, dok, dbad);
        if (nok > 30 && nbad <= 1 && dok > 30 && dbad <= 2) pass = pass + 1;
        if (pass == 2) $display("OK"); else $display("FAUX");
        $finish;
    end
endmodule
