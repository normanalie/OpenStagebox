`timescale 1ns/1ps
// Banc des flux larges du chemin audio (S16, identité STG-1608 : jusqu'à 18 voies par flux émis,
// 12 sorties reçues dont 8 vers les DAC). Deux flux émis :
//  - flux 0, adressé à nous-mêmes et rebouclé sur la réception (flux reçu de même taille) ;
//  - flux 1, vers une autre adresse (02:53:44:38:00:11, flux 8), ignoré par la réception.
// -DLG=2 (32 échantillons) : le set_config relevé face à LV1 sur un S16 avec IN 1-16 patchées,
// flux 0 = entrées 0 à 10 (11 voies), flux 1 = entrées 11 à 15 puis 2 voies muettes (AES).
// Sinon (8 ou 16 échantillons) : flux 0 de 12 voies, ordre mêlé, une voie muette ; flux 1 de
// 18 voies, ordre mêlé, voies 10 et 17 muettes, entrée 9 au rang 16.
// Signal de test sur l'entrée 0 seulement ; les autres entrées ont chacune une valeur fixe
// ((k + 1) x 2^16) : une erreur de code de voie se voit au bit près. La carte de réception envoie
// les rangs 0 à 7 du flux reçu aux sorties 0 à 7 ; les rangs 8 et suivants (casque, AES) à rien.
// Écrit audio_tx.txt (une trame émise par ligne, FCS compris) et audio_dac.txt (compteur du
// maître, 8 sorties), comme sim/tb_audio.v.
`ifndef LG
`define LG 1
`endif
module tb_audio_wide;
    localparam [1:0] LG = `LG;
    localparam [7:0] FPP = LG == 0 ? 8'd8 : LG == 1 ? 8'd16 : 8'd32;
    localparam [6:0] LAT = LG == 2 ? 7'd80 : 7'd48;
    reg c16 = 0; always #31.25 c16 = ~c16;
    reg clk = 0; always #5 clk = ~clk;
    reg en = 0; always @(posedge clk) en <= ~en;

    reg [8:0] div = 0; reg tick = 0; reg [31:0] st = 1000;
    always @(posedge c16) begin
        tick <= 0;
        if (div == 332) begin div <= 0; tick <= 1; st <= st + 1; end else div <= div + 1;
    end

    reg we = 0, re = 0; reg [4:0] ra = 0; reg [31:0] wd = 0; wire [31:0] rd;
    wire txen; wire [1:0] txd; wire hold;
    wire [191:0] dac;
    localparam [47:0] MAC = 48'h010038445302;            // 02:53:44:38:00:01
    reg loop = 1;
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
    task hdr(input [1:0] slot, input [5:0] i, input [7:0] b);
        wr(13, {16'b0, slot, i, b});
    endtask

    integer ft, fd, k;
    reg [1:0] cnt = 0; reg [7:0] sh = 0; reg in_f = 0, sfd = 0;
    always @(posedge clk) if (en) begin
        if (txen) begin
            if (!sfd) begin if (txd == 2'b11) begin sfd <= 1; cnt <= 0; end end
            else begin
                sh = {txd, sh[7:2]}; cnt <= cnt + 1;
                if (cnt == 3) $fwrite(ft, "%02x", sh);
            end
            in_f <= 1;
        end else if (in_f) begin in_f <= 0; sfd <= 0; $fwrite(ft, "\n"); end
    end
    always @(posedge c16) if (tick) begin
        $fwrite(fd, "%0d", st + 32'd5000);
        for (k = 0; k < 8; k = k + 1) $fwrite(fd, " %0d", $signed(dac[24*k +: 24]));
        $fwrite(fd, "\n");
    end

    // codes des voies (0 à 15 : entrée, 16 : silence), rangs 0 à 17 de chaque flux
    reg [4:0] c0 [0:17]; reg [4:0] c1 [0:17]; integer n0, n1;
    reg [31:0] r14, r15, r19, r20, r21, r22, r23;
    reg [7:0] h [0:47];
    integer i, j;
    initial begin
        for (i = 0; i < 18; i = i + 1) begin c0[i] = 16; c1[i] = 16; end
        if (LG == 2) begin
            n0 = 11; n1 = 7;
            for (i = 0; i < 11; i = i + 1) c0[i] = i;
            for (i = 0; i < 5; i = i + 1) c1[i] = 11 + i;          // rangs 5 et 6 : AES, muettes
        end else begin
            n0 = 12; n1 = 18;
            c0[0] = 4; c0[1] = 0; c0[2] = 9; c0[3] = 16; c0[4] = 15; c0[5] = 12;
            c0[6] = 1; c0[7] = 7; c0[8] = 2; c0[9] = 3; c0[10] = 5; c0[11] = 6;
            for (i = 0; i < 16; i = i + 1) c1[i] = (5 * i + 1) % 16;
            c1[10] = 16; c1[16] = 9; c1[17] = 16;
        end
        r14 = 0; r15 = 0; r19 = 0; r20 = 0; r21 = 0; r22 = 0; r23 = 0;
        for (i = 0; i < 8; i = i + 1) begin
            r14 = r14 | {28'b0, c0[i][3:0]} << (4 * i); r19 = r19 | {31'b0, c0[i][4]} << i;
            r15 = r15 | {28'b0, c1[i][3:0]} << (4 * i); r19 = r19 | {31'b0, c1[i][4]} << (8 + i);
            r20 = r20 | {28'b0, c0[8 + i][3:0]} << (4 * i); r22 = r22 | {31'b0, c0[8 + i][4]} << i;
            r21 = r21 | {28'b0, c1[8 + i][3:0]} << (4 * i); r22 = r22 | {31'b0, c1[8 + i][4]} << (8 + i);
        end
        r23 = {12'b0, c1[17], c1[16], c0[17], c0[16]};

        ft = $fopen("audio_tx.txt", "w"); fd = $fopen("audio_dac.txt", "w");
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
        for (i = 0; i < 48; i = i + 1) hdr(1, i, i == 5 ? 8'h11 : i == 46 ? 8'd8 : h[i]);
        wr(1, 32'd5000);
        wr(2, {25'b0, LAT});
        wr(18, {16'b0, 6'b0, LG, LG, LG, LG, LG});
        wr(3, 32'h12345678);
        wr(4, 32'h87ccbbaa);                             // flux reçu 0 : source ..aa:bb:cc, flux 7
        for (j = 0; j < 8; j = j + 1) wr(12, {22'b0, 2'd0, j[3:0], 1'b1, j[2:0]});   // rang j -> sortie j
        wr(19, r19); wr(22, r22); wr(23, r23);
        wr(14, r14); wr(20, r20); wr(8, 32'h10 | (n0 & 15) | (n0 & 16) << 1);
        wr(15, r15); wr(21, r21); wr(9, 32'h10 | (n1 & 15) | (n1 & 16) << 1);
        wr(0, 32'h000101);                               // réception ; signal de test sur l'entrée 0
        #20000000;
        loop = 0;
        #10000000;
        $fclose(ft); $fclose(fd);
        $finish;
    end
endmodule
