`timescale 1ns/1ps
// Banc du VU-mètre de façade (rtl/front_meter.v) avec un modèle de 74HC595 : décalage sur le
// front montant de SCK (SER -> Q0 interne, puis vers Q7), recopie sur le front montant de RCLK.
// Vérifie : octet reçu au bit près (Q0 = bit 0 du motif), cadence de 1 ms, horloge à 1 MHz,
// exactement 8 fronts de SCK par envoi, aucun front de RCLK pendant le décalage, verrou
// au repos à 1, polarité (INVERT et bit 9), ordre inversé (bit 10), forçage JTAG prioritaire.
module tb_front_meter;
    reg clk = 0; always #31.25 clk = ~clk;      // 16 MHz
    reg [7:0] pattern = 8'h00;
    reg [10:0] ctl = 0;
    wire sdo, sck, cs;
    front_meter dut (.clk(clk), .pattern(pattern), .ctl(ctl), .sdo(sdo), .sck(sck), .cs(cs));

    // ---- modèle du 74HC595
    reg [7:0] sr = 8'h5A, q = 8'h5A;            // contenu quelconque à la mise sous tension
    integer nsck = 0, nrclk = 0, errors = 0;
    realtime t_rclk = 0, t_prev = 0, t_sck = 0, per_sck = 0;
    always @(posedge sck) begin
        sr <= {sr[6:0], sdo}; nsck = nsck + 1;
        if (t_sck > 0) per_sck = $realtime - t_sck;
        t_sck = $realtime;
        if (cs) begin $display("ERREUR : front de SCK verrou haut"); errors = errors + 1; end
    end
    always @(posedge cs) if ($realtime > 1) begin
        q <= sr; nrclk = nrclk + 1;
        t_prev = t_rclk; t_rclk = $realtime;
        if (nsck != 8) begin $display("ERREUR : %0d fronts de SCK dans l'envoi", nsck); errors = errors + 1; end
        nsck = 0;
    end
    // la donnée ne change jamais pendant que SCK est haut
    always @(sdo) if (sck) begin $display("ERREUR : SDO change SCK haut"); errors = errors + 1; end

    task expect(input [7:0] want, input [255:0] what);
        begin
            @(posedge cs); @(posedge cs); #1;     // un envoi complet après le changement
            if (q !== want) begin
                $display("ERREUR %0s : Q = %b, attendu %b", what, q, want); errors = errors + 1;
            end else $display("ok %0s : Q = %b", what, q);
        end
    endtask

    initial begin
        // au repos avant le premier envoi : verrou haut, horloge basse
        #10;
        if (cs !== 1'b1 || sck !== 1'b0) begin $display("ERREUR : repos"); errors = errors + 1; end
        // INVERT = 0 par défaut : LED allumée = 1 électrique (relevé sur carte)
        pattern = 8'h00; expect(8'h00, "motif 00, actif haut");
        pattern = 8'h01; expect(8'h01, "motif 01 (CLIP), actif haut");
        pattern = 8'h80; expect(8'h80, "motif 80 (SIG), actif haut");
        pattern = 8'hA5; expect(8'hA5, "motif A5, actif haut");
        // cadence : 1 ms entre deux verrous, horloge à 1 MHz
        if (t_rclk - t_prev < 999999 || t_rclk - t_prev > 1000001) begin
            $display("ERREUR : période %0t", t_rclk - t_prev); errors = errors + 1;
        end else $display("ok période 1 ms");
        if (per_sck < 999 || per_sck > 1001) begin
            $display("ERREUR : SCK %0t ns", per_sck); errors = errors + 1;
        end else $display("ok SCK 1 MHz");
        // polarité inversée par JTAG : actif bas
        ctl = 11'h200; pattern = 8'hA5; expect(8'h5A, "bit 9, actif bas");
        pattern = 8'h01; expect(8'hFE, "bit 9, CLIP actif bas");
        // ordre inversé
        ctl = 11'h400; pattern = 8'h01; expect(8'h80, "bit 10, Q0 <-> Q7");
        pattern = 8'h0E; expect(8'h70, "bit 10, 0E");
        // forçage prioritaire sur le motif du firmware
        ctl = 11'h103; pattern = 8'hF0; expect(8'h03, "forcage 03, actif haut");
        ctl = 11'h3C3; expect(8'h3C, "forcage C3, actif bas");
        ctl = 11'h001; pattern = 8'h18; expect(8'h18, "sans forcage, motif du firmware");
        if (errors == 0) $display("OK front_meter, %0d envois", nrclk);
        else $display("ECHEC front_meter, %0d erreurs", errors);
        $finish;
    end
endmodule
