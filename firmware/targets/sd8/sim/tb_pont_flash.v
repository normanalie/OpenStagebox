// Banc du pont JTAG -> SPI (rtl/pont_flash/pont_flash.v) face à un modèle d'AT45DB081E en pages
// de 264 octets et à un « MCU » qui peut agiter le bus.
// Scénario lu dans pf_in.txt (écrit par tests/sim/test_pont_flash.py), une action par ligne :
//   M n           le MCU fait n fronts d'horloge sur R14 (il pilote R14, P10 et T2)
//   W n           attente de n cycles de 16 MHz
//   B             instruction BYPASS (ni USER1 ni USER2)
//   S c n bits    scan de n bits sur USER c (bits de TDI, premier sorti en premier)
// Sortie pf_out.txt : une ligne de bits TDO par scan. Fin : compteurs du modèle de flash.
`timescale 1ns/1ps
module tb;
    reg clk16 = 0;
    always #31.25 clk16 = ~clk16;

    // TAP simplifiée : états Capture-DR, Shift-DR et repos, sur le front montant de TCK.
    reg tck = 0, tdi = 0, sel1 = 0, sel2 = 0, shift = 0, capture = 0;
    wire tdo1, tdo2;
    reg tdo_pin = 0;
    always @(negedge tck) tdo_pin <= sel1 ? tdo1 : tdo2;   // TDO mis à jour sur front descendant

    wire sck_o, si_o, cs_n_o, oe;
    reg mcu = 0, mcu_sck = 1;
    wire sck  = oe ? sck_o  : mcu ? mcu_sck : 1'b1;      // pull-up du MCU (entrées)
    wire si   = oe ? si_o   : mcu ? 1'b0    : 1'b1;
    wire cs_n = oe ? cs_n_o : 1'b1;
    wire so;
    integer conflits = 0;
    always @(posedge clk16) if (oe && mcu) conflits = conflits + 1;

    pont_flash_coeur #(.CALME_BITS(8)) dut (
        .tck(tck), .tdi(tdi), .sel1(sel1), .sel2(sel2), .shift(shift), .capture(capture),
        .tdo1(tdo1), .tdo2(tdo2), .clk16(clk16), .sck_o(sck_o), .si_o(si_o), .cs_n_o(cs_n_o),
        .oe(oe), .sck_i(sck), .si_i(si), .so_i(so), .cs_n_i(cs_n));

    // ---- Modèle AT45DB081E (lecture seule, pages de 264 octets) ----
    reg [7:0] mem [0:4096*264-1];
    integer i;
    initial for (i = 0; i < 4096 * 264; i = i + 1)
        mem[i] = ((i / 264) * 7 + (i % 264) * 13 + ((i / 264) >> 3)) & 8'hFF;
    integer nb = 0, ptr = 0, autres = 0, sel_cs = 0;
    reg [7:0] op = 0;
    reg [23:0] ad = 0;
    reg [7:0] octet = 8'hFF;
    reg so_r = 1'b1;
    reg [39:0] idb = 40'h1F25000100;
    assign so = cs_n ? 1'b1 : so_r;                      // pull-up quand la flash est muette
    always @(negedge cs_n) begin nb = 0; sel_cs = sel_cs + 1; end
    always @(posedge sck) if (!cs_n) begin
        if (nb < 8) op = {op[6:0], si};
        else if (nb < 32) ad = {ad[22:0], si};
        nb = nb + 1;
        if (nb == 8 && !(op == 8'h9F || op == 8'hD7 || op == 8'h03)) autres = autres + 1;
        if (nb == 32 && op == 8'h03) ptr = ad[20:9] * 264 + ad[8:0];
    end
    always @(negedge sck) if (!cs_n) begin
        // Après le dernier bit de commande, un bit de données par front descendant.
        if (op == 8'h9F && nb >= 8)       so_r <= idb[39 - ((nb - 8) % 40)];
        else if (op == 8'hD7 && nb >= 8)  so_r <= (((nb - 8) / 8) % 2 == 0) ? 8'hA4 >> (7 - (nb - 8) % 8) : 1'b0;
        else if (op == 8'h03 && nb >= 32) begin
            so_r <= mem[(ptr + (nb - 32) / 8) % (4096 * 264)][7 - (nb - 32) % 8];
        end else so_r <= 1'b1;
    end

    task scan(input integer c, input integer n, input integer fin, input integer fout);
        integer k, ch;
        begin
            sel1 = (c == 1); sel2 = (c == 2);
            #400;
            // Capture-DR pendant un front, puis Shift-DR pendant n fronts.
            capture = 1; #250 tck = 1; #20 capture = 0; shift = 1; #230 tck = 0;
            for (k = 0; k < n; k = k + 1) begin
                ch = $fgetc(fin);
                #200 tdi = (ch == "1");
                #50 tck = 1;
                $fwrite(fout, "%0d", tdo_pin);
                if (k == n - 1) begin #20 shift = 0; #230 tck = 0; end
                else begin #250 tck = 0; end
            end
            $fwrite(fout, "\n");
            #250 tck = 1; #250 tck = 0;                     // Exit1-DR -> Update-DR
            #250 tck = 1; #250 tck = 0;
        end
    endtask

    integer fin, fout, r, n, c, k;
    reg [7:0] act;
    initial begin
        fin = $fopen("pf_in.txt", "r");
        fout = $fopen("pf_out.txt", "w");
        while (!$feof(fin)) begin
            r = $fscanf(fin, " %c", act);
            if (r == 1) begin
                if (act == "M") begin
                    r = $fscanf(fin, " %d", n);
                    mcu = 1;
                    for (k = 0; k < n; k = k + 1) begin #500 mcu_sck = 0; #500 mcu_sck = 1; end
                    mcu = 0;
                end else if (act == "B") begin
                    sel1 = 0; sel2 = 0;                     // instruction BYPASS
                end else if (act == "W") begin
                    r = $fscanf(fin, " %d", n);
                    repeat (n) @(posedge clk16);
                end else if (act == "S") begin
                    r = $fscanf(fin, " %d %d ", c, n);
                    scan(c, n, fin, fout);
                end
            end
        end
        sel1 = 0; sel2 = 0;
        $fwrite(fout, "FIN conflits=%0d autres=%0d selections=%0d\n", conflits, autres, sel_cs);
        $fclose(fout);
        $finish;
    end
endmodule
