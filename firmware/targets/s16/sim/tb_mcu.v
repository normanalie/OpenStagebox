`timescale 1ns/1ps
// Banc du bus du MCU (rtl/mcu/mcu_bus.v) : version attendue par le MCU du S16, boîte de
// réception auxiliaire du port A, registres 0x0B, 0x0E et 0x0F. Le MCU est simulé avec ses
// niveaux de 190 ns. L'aiguillage de la PLL (top.v) est reproduit ici et vérifié bit à bit :
// la PLL ne voit que les sélections SEL1 faites avec 0x0B = 2.
// Imprime OK ou FAUX.
module tb_mcu;
    reg clk = 0; always #31.25 clk = ~clk;
    reg sck = 0, sel0_n = 1, sel1_n = 1, mosi = 0;
    wire miso, miso_oe;
    reg mb_we = 0, mb_go = 0; reg [3:0] mb_a = 0; reg [31:0] mb_wd = 0;
    wire mb_full; wire [15:0] mb_acks, mb_reads;
    wire [31:0] r0e, r0b;
    wire [15:0] r0e_n;
    reg run = 1; reg [1:0] link = 2'b11; reg [3:0] led = 0;
    mcu_bus dut (.clk(clk), .sck(sck), .sel0_n(sel0_n), .sel1_n(sel1_n), .mosi(mosi),
        .miso(miso), .miso_oe(miso_oe), .run(run), .link(link), .led(led), .r0e(r0e), .r0b(r0b), .r0e_n(r0e_n),
        .last_addr(), .last_data(), .last_raddr(), .last_rval(), .wcount(), .rcount(), .nframes(),
        .nbad(), .nspi(), .minlo(), .minhi(), .fptr(), .wptr(), .sptr(),
        .fra(7'd0), .frd(), .wra(6'd0), .wrd(), .sra(8'd0), .srd(),
        .mb_we(mb_we), .mb_a(mb_a), .mb_wd(mb_wd), .mb_go(mb_go),
        .mb_full(mb_full), .mb_acks(mb_acks), .mb_reads(mb_reads));
    // aiguillage de la PLL, comme dans top.v ; modèle de PLL : octets reçus pendant sa sélection
    wire pll_sel = ~sel1_n & (r0b[2:0] == 3'd2);
    wire pll_cs_n = ~pll_sel, pll_sck = pll_sel & sck, pll_din = pll_sel & mosi;
    reg [63:0] pll_rx = 0; integer pll_bits = 0, pll_glitch = 0;
    always @(posedge pll_sck) begin pll_rx = {pll_rx[62:0], pll_din}; pll_bits = pll_bits + 1; end
    always @(pll_sck or pll_din) if (pll_cs_n && (pll_sck || pll_din)) pll_glitch = pll_glitch + 1;

    task frame(input typ, input [31:0] v, output [31:0] rd);
        integer i; reg [32:0] w;
        begin
            w = {typ, v}; rd = 0;
            sel0_n = 0; #400;
            for (i = 32; i >= 0; i = i - 1) begin
                mosi = w[i]; #190 sck = 1; #100 if (i < 32) rd = {rd[30:0], miso}; #90 sck = 0;
            end
            #200 sel0_n = 1; #400;
        end
    endtask
    reg [31:0] dummy;
    task wr(input [31:0] a, input [31:0] d); begin frame(1, a & 32'h7fffffff, dummy); frame(0, d, dummy); end endtask
    task rdr(input [31:0] a, output [31:0] d); begin frame(1, a | 32'h80000000, dummy); frame(0, 0, d); end endtask
    task spi1(input [7:0] b); integer i; begin
        for (i = 7; i >= 0; i = i - 1) begin mosi = b[i]; #190 sck = 1; #190 sck = 0; end end endtask

    integer ok = 1, i;
    reg [31:0] v;
    initial begin
        #1000;
        // sélection SEL1 avant toute écriture de 0x0B (0 au départ) : la PLL ne voit rien
        sel1_n = 0; #300; for (i = 0; i < 6; i = i + 1) spi1(8'hFF); #300 sel1_n = 1; #2000;
        // version attendue par le MCU du S16
        rdr(32'h10, v); if (v != 32'h80030002) begin ok = 0; $display("version %h", v); end
        // 0x0B = 2 : la PLL reçoit exactement les octets du MCU (mode interne 48 kHz)
        wr(32'h0B, 2);
        if (r0b != 2) begin ok = 0; $display("0x0B = %h", r0b); end
        sel1_n = 0; #300; spi1(8'h9E); spi1(8'h86); spi1(8'h00); spi1(8'h31); spi1(8'h26); spi1(8'hE9); #300 sel1_n = 1; #2000;
        if (pll_bits != 48 || pll_rx[47:0] != 48'h9E86003126E9) begin ok = 0; $display("PLL : %0d bits, %h", pll_bits, pll_rx[47:0]); end
        // 0x0B = 0, 1, 3 (valeurs du SD8) : rien vers la PLL, ni horloge ni donnée
        wr(32'h0B, 0); sel1_n = 0; #300; spi1(8'hA5); #300 sel1_n = 1; #2000;
        wr(32'h0B, 1); sel1_n = 0; #300; spi1(8'h5A); #300 sel1_n = 1; #2000;
        wr(32'h0B, 3); sel1_n = 0; #300; spi1(8'hFF); #300 sel1_n = 1; #2000;
        if (pll_bits != 48 || pll_glitch != 0) begin ok = 0; $display("PLL hors sélection : %0d bits, %0d fronts", pll_bits, pll_glitch); end
        wr(32'h0B, 2);
        // boîte aux lettres
        rdr(32'h43002, v); if (v != 0) begin ok = 0; $display("boîte pleine au départ"); end
        for (i = 0; i < 15; i = i + 1) begin
            @(posedge clk) begin mb_we <= 1; mb_a <= i; mb_wd <= 32'h1000 * i + 7; end
        end
        @(posedge clk) begin mb_we <= 0; mb_go <= 1; end
        @(posedge clk) mb_go <= 0;
        rdr(32'h43002, v); if (v != 1) begin ok = 0; $display("état %h", v); end
        for (i = 0; i < 15; i = i + 1) begin
            rdr(32'h42000 + i, v); if (v != 32'h1000 * i + 7) begin ok = 0; $display("mot %0d = %h", i, v); end
        end
        wr(32'h43002, 1);
        rdr(32'h43002, v); if (v != 0 || mb_acks != 1 || mb_reads != 1) begin ok = 0; $display("acquittement %h %0d %0d", v, mb_acks, mb_reads); end
        rdr(32'h42100, v); if (v != 0) begin ok = 0; $display("tampon 1 non vide"); end
        // registre 0x0F : bits 3:0 du firmware, absence réelle de lien toujours visible (bit 2 = A, bit 3 = B)
        for (i = 0; i < 64; i = i + 1) begin
            led = i[3:0]; link = i[5:4]; run = i[0] ^ i[5];
            rdr(32'h0F, v);
            if (v != {run, 27'b0, led[3], led[2] | ~link[0], led[1:0]} || (!link[0] && !v[2])) begin
                ok = 0; $display("0x0F = %h pour led %b lien %b", v, led, link);
            end
        end
        // compteur d'écritures de 0x0E (le firmware attend la première avant de lire le sélecteur)
        if (r0e_n != 0) begin ok = 0; $display("0x0E écrit %0d fois au départ", r0e_n); end
        wr(32'h0E, 32'h00008000); wr(32'h0D, 5); wr(32'h0E, 32'h00028000);
        if (r0e_n != 2 || r0e != 32'h00028000) begin ok = 0; $display("0x0E : %0d écritures, %h", r0e_n, r0e); end
        if (ok) $display("OK"); else $display("FAUX");
        $finish;
    end
endmodule
