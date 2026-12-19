`timescale 1ns/1ps
// Banc du chemin audio : le signal de test est émis en paquets SoundGrid, les paquets sont
// rebouclés sur la réception, et les sorties doivent rendre le signal, retardé. Les flux émis 1
// à 3 vont à d'autres adresses (02:53:44:38:00:11 à 13, flux 8 à 10) : la réception les ignore.
// Écrit audio_tx.txt (une trame émise par ligne, FCS compris) et audio_dac.txt (une ligne par
// échantillon : compteur du maître, 8 sorties). 16 entrées, comme le S16 ; la voie silencieuse du
// flux 0 a pour code 16 + 9 (bit 4 dans le registre 19).
// Taille des paquets : -DLG=0, 1 ou 2 pour 8, 16 ou 32 échantillons (16 par défaut), flux émis 0
// et flux reçu ; -DLG1, -DLG2, -DLG3 pour les flux émis 1 à 3 (par défaut, comme LG). Retard de
// lecture 48, ou 80 à 32 échantillons.
`ifndef LG
`define LG 1
`endif
`ifndef LG1
`define LG1 `LG
`endif
`ifndef LG2
`define LG2 `LG
`endif
`ifndef LG3
`define LG3 `LG
`endif
module tb_audio;
    localparam [1:0] LG = `LG;
    localparam [7:0] FPP = LG == 0 ? 8'd8 : LG == 1 ? 8'd16 : 8'd32;
    localparam [1:0] LG1 = `LG1, LG2 = `LG2, LG3 = `LG3;
    function [7:0] fppof(input [1:0] g); fppof = g == 2'd0 ? 8'd8 : g == 2'd1 ? 8'd16 : 8'd32; endfunction
    localparam [6:0] LAT = LG == 2 ? 7'd80 : 7'd48;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg clk = 0; always #5 clk = ~clk;
    reg en = 0; always @(posedge clk) en <= ~en;

    // un échantillon tous les 333 cycles (48 048 Hz, peu importe ici)
    reg [8:0] div = 0; reg tick = 0; reg [31:0] st = 1000;
    always @(posedge c16) begin
        tick <= 0;
        if (div == 332) begin div <= 0; tick <= 1; st <= st + 1; end else div <= div + 1;
    end

    reg we = 0, re = 0; reg [4:0] ra = 0; reg [31:0] wd = 0; wire [31:0] rd;
    wire txen; wire [1:0] txd; wire hold;
    wire [191:0] dac;
    localparam [47:0] MAC = 48'h010038445302;            // 02:53:44:38:00:01, premier octet en poids faible
    reg loop = 1;
    // ADC : une valeur différente par voie (voie k = (k + 1) x 2^16), lue sur les entrées impaires
    // (sans signal de test) ; une erreur de sélection de voie change la crête lue.
    localparam [383:0] ADC = {24'h100000, 24'h0F0000, 24'h0E0000, 24'h0D0000,
                              24'h0C0000, 24'h0B0000, 24'h0A0000, 24'h090000,
                              24'h080000, 24'h070000, 24'h060000, 24'h050000,
                              24'h040000, 24'h030000, 24'h020000, 24'h010000};
    audio dut (.c16(c16), .tick(tick), .st(st),
               .reg_we(we), .reg_re(re), .reg_a(ra), .reg_wd(wd), .reg_rd(rd),
               .adc(ADC), .dac(dac),
               .clk(clk), .rx_en(en), .rx_dv(txen & loop), .rx_d(txd), .mac(MAC),
               .tx_en(en), .txq_idle(1'b1), .tx_hold(hold), .txen(txen), .txd(txd));

    task wr(input [4:0] a, input [31:0] d);
        begin @(posedge c16); #1 we = 1; ra = a; wd = d; @(posedge c16); #1 we = 0; end
    endtask
    task rdpk(input [4:0] n, output [31:0] v);           // lecture d'une crête (la remet à zéro)
        begin @(posedge c16); #1 re = 1; ra = n; @(posedge c16); #1 re = 0; v = rd; end
    endtask
    task hdr(input [1:0] slot, input [5:0] i, input [7:0] b);
        wr(13, {16'b0, slot, i, b});
    endtask

    // trames émises, octet par octet
    integer ft, fd, nb = 0, k;
    reg [1:0] cnt = 0; reg [7:0] sh = 0; reg in_f = 0, sfd = 0;
    always @(posedge clk) if (en) begin
        if (txen) begin
            if (!sfd) begin if (txd == 2'b11) begin sfd <= 1; cnt <= 0; end end
            else begin
                sh = {txd, sh[7:2]}; cnt <= cnt + 1;
                if (cnt == 3) begin $fwrite(ft, "%02x", sh); nb = nb + 1; end
            end
            in_f <= 1;
        end else if (in_f) begin in_f <= 0; sfd <= 0; $fwrite(ft, "\n"); end
    end
    always @(posedge c16) if (tick) begin
        $fwrite(fd, "%0d", st + 32'd5000);
        for (k = 0; k < 8; k = k + 1) $fwrite(fd, " %0d", $signed(dac[24*k +: 24]));
        $fwrite(fd, "\n");
    end

    reg [47:0] eth_dst; integer i, j; integer fp; reg [31:0] pv;
    reg [7:0] h [0:47];
    initial begin
        ft = $fopen("audio_tx.txt", "w"); fd = $fopen("audio_dac.txt", "w");
        // en-tête d'un paquet audio adressé à nous-mêmes, venant de 00:1c:d1:aa:bb:cc, flux 7
        for (i = 0; i < 48; i = i + 1) h[i] = 0;
        h[0] = 8'h02; h[1] = 8'h53; h[2] = 8'h44; h[3] = 8'h38; h[4] = 8'h00; h[5] = 8'h01;
        h[6] = 8'h00; h[7] = 8'h1c; h[8] = 8'hd1; h[9] = 8'haa; h[10] = 8'hbb; h[11] = 8'hcc;
        h[12] = 8'h89; h[13] = 8'h08;
        h[14] = 8'h01; h[15] = 8'h05; h[16] = 8'h03; h[18] = 8'h01; h[19] = 8'h10;
        h[20] = 8'h01; h[22] = 8'h01;
        h[28] = 8'h78; h[29] = 8'h56; h[30] = 8'h34; h[31] = 8'h12;        // jeton 0x12345678
        h[44] = FPP; h[46] = 8'h07;
        #2000;
        for (i = 0; i < 48; i = i + 1) hdr(0, i, h[i]);
        for (j = 1; j < 4; j = j + 1)
            for (i = 0; i < 48; i = i + 1)
                hdr(j, i, i == 5 ? 8'h10 + j : i == 46 ? 8'd7 + j :
                          i == 44 ? fppof(j == 1 ? LG1 : j == 2 ? LG2 : LG3) : h[i]);
        wr(1, 32'd5000);                                 // compteur du maître = st + 5000
        wr(2, {25'b0, LAT});                             // retard de lecture
        wr(18, {16'b0, 6'b0, LG, LG3, LG2, LG1, LG});     // tailles : flux reçu 0, flux émis 0 à 3
        wr(3, 32'h12345678);
        wr(4, 32'h87ccbbaa);                             // flux reçu 0 : source ..aa:bb:cc, flux 7
        // 3 voies émises : entrée 0, silence, entrée 2 ; rangées dans les sorties 6, 4 et 1
        wr(12, {22'b0, 2'd0, 4'd0, 1'b1, 3'd6});
        wr(12, {22'b0, 2'd0, 4'd1, 1'b1, 3'd4});
        wr(12, {22'b0, 2'd0, 4'd2, 1'b1, 3'd1});
        wr(14, {20'b0, 4'd2, 4'd9, 4'd0});               // entrée 0, silence (code 16 + 9), entrée 2
        wr(8, 32'h13);                                   // flux émis 0 actif, 3 voies
        wr(15, {24'h0, 4'd14, 4'd3});                    // flux 1 : entrées 3 et 14
        wr(9, 32'h12);
        wr(16, 32'hFEDCBA98);                            // flux 2 : entrées 8 à 15
        wr(10, 32'h18);
        wr(19, 32'hFF000002);                            // flux 3 : aucune voie, toutes en silence
        wr(17, 32'h0);                                   // flux 3 : flux d'horloge, en-tête seul
        wr(11, 32'h10);
        wr(0, 32'h555501);                               // réception ; signal de test sur les entrées paires
        #20000000;                                       // 20 ms : les 24 crêtes (16 entrées, 8 sorties)
        fp = $fopen("audio_pk.txt", "w");
        for (i = 0; i < 16; i = i + 1) begin rdpk(16 + i, pv); $fwrite(fp, "%0d\n", pv); end
        for (i = 0; i < 8; i = i + 1) begin rdpk(8 + i, pv); $fwrite(fp, "%0d\n", pv); end
        $fclose(fp);
        #5000000;
        loop = 0;                                        // plus de paquets : les sorties doivent se taire
        #10000000;
        $fclose(ft); $fclose(fd);
        $finish;
    end
endmodule
