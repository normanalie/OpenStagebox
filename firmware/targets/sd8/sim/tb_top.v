`timescale 1ns/1ps
// Banc d'essai du système complet : la gateware entière exécute le vrai firmware.
// Les trames de rx.hex sont injectées sur le port A comme le ferait le PHY ; tout ce que le
// SD8 émet est écrit dans tx.txt (une trame par ligne, FCS compris) ; la chaîne JTAG est lue à
// la fin et écrite dans jtag.txt (une ligne de 0 et de 1, premier bit sorti en premier).
// Piloté par tests/sim/test_top.py, qui prépare rx.hex et vérifie les résultats.
//
// rx.hex : pour chaque trame, longueur (2 octets, poids faible d'abord) puis les octets sans
// FCS ; une longueur nulle termine. Longueur FFFF : pause, de la durée donnée par les 2 octets
// suivants en dixièmes de milliseconde.
//
// Le MCU est simulé sur son bus de registres (niveaux de 190 ns) : il écrit 0x0E comme le ferait
// reg_init (0) puis la lecture du sélecteur (position SEL_POS dans les bits 15:14, modèle dans
// le bit 17), et SEL_LATE (si défini) plus tard, après le choix du mode. SEL_POS = -1 : MCU muet.
// À la fin, il lit le registre 0x0F (LED), écrit dans r0f.txt.
`ifndef SEL_POS
`define SEL_POS 2
`endif
`ifndef BOOT_NS
`define BOOT_NS 5000000
`endif
`ifndef TAIL_NS
`define TAIL_NS 30000000
`endif
module tb_top;
    reg clk100 = 0; always #5 clk100 = ~clk100;
    reg clk16 = 0; always #31.25 clk16 = ~clk16;
    reg drck = 0, shift = 0;
    wire tdo;
    wire rclk0, rclk1, txen0, txen1, n_phyrst, mdc, miso;
    wire [1:0] txd0, txd1;
    reg dv = 0; reg [1:0] rxd = 0;
    reg sck = 0, sel0_n = 1, mosi = 0;
    wire mdio; pullup (mdio);            // pas de PHY : tous les registres lus valent FFFF (lien établi)
    wire [1023:0] dbg;

    // Modèle de la PLL : 512 fois le word clock reçu, période recalculée à chaque front.
    wire pll_in, pll_cs_n, pll_din, pll_sck;
    reg pll_out = 0;
    realtime tp = 0, per = 0;
    always @(posedge pll_in) begin if (tp != 0) per = ($realtime - tp) / 1024.0; tp = $realtime; end
    always begin if (per > 0) #(per) pll_out = ~pll_out; else #1000; end

    top #(.RSTW(6), .GATE(160000)) dut (.fpgaclk(1'b0),
        .phy0_rclk(rclk0), .phy0_txen(txen0), .phy0_txd(txd0), .phy0_dv(dv), .phy0_err(1'b0), .phy0_rxd(rxd),
        .phy1_rclk(rclk1), .phy1_txen(txen1), .phy1_txd(txd1), .phy1_dv(1'b0), .phy1_err(1'b0), .phy1_rxd(2'b00),
        .n_phyrst(n_phyrst), .phymdc(mdc), .phymdio(mdio),
        .spi_clk(sck), .sel0_n(sel0_n), .sel1_n(1'b1), .spi_mosi(mosi), .spi_miso(miso),
        .u1tx(1'b1), .u1rx(1'b1),
        .pll_in(pll_in), .pll_cs_n(pll_cs_n), .pll_din(pll_din), .pll_sck(pll_sck), .pll_out(pll_out), .adc_d0(1'b0),
        .sim_clk100(clk100), .sim_clk16(clk16), .sim_dbg(dbg),
        .sim_drck(drck), .sim_shift(shift), .sim_tdo(tdo));

    function [31:0] crc8(input [31:0] c, input [7:0] b);
        integer k; reg [31:0] r;
        begin
            r = c ^ b;
            for (k = 0; k < 8; k = k + 1) r = r[0] ? (r >> 1) ^ 32'hEDB88320 : r >> 1;
            crc8 = r;
        end
    endfunction

    // ---------------------------------------------------------------- vers le SD8
    // Le PHY change ses sorties 8 ns après le front montant de l'horloge qu'il reçoit.
    task send_byte(input [7:0] b);
        integer k;
        for (k = 0; k < 4; k = k + 1) begin @(posedge rclk0); #8 dv = 1; rxd = b >> (2 * k); end
    endtask
    reg [7:0] rx [0:65535];
    integer pos = 0, n, i, nsent = 0;
    reg [31:0] c;
    task send_frame;
        begin
            c = 32'hFFFFFFFF;
            for (i = 0; i < 7; i = i + 1) send_byte(8'h55);
            send_byte(8'hD5);
            for (i = 0; i < n || i < 60; i = i + 1) begin
                send_byte(i < n ? rx[pos + i] : 8'h00);
                c = crc8(c, i < n ? rx[pos + i] : 8'h00);
            end
            c = ~c;
            for (i = 0; i < 4; i = i + 1) send_byte(c >> (8 * i));
            @(posedge rclk0); #8 dv = 0; rxd = 0;
            nsent = nsent + 1;
        end
    endtask

    // ---------------------------------------------------------------- depuis le SD8
    integer ftx, fst, nd = 0, ntx = 0;
    reg [7:0] cur = 0; reg started = 0; reg txp = 0;
    always @(posedge rclk0) begin
        txp <= txen0;
        if (txen0) begin
            if (!started) begin if (txd0 == 2'b11) begin       // délimiteur : compteur du maître à cet instant
                started <= 1; nd <= 0; $fwrite(fst, "%08x\n", dut.au.mt);
            end end
            else begin
                cur = {txd0, cur[7:2]};
                nd <= nd + 1;
                if (nd % 4 == 3) $fwrite(ftx, "%02x", cur);
            end
        end else if (txp) begin $fwrite(ftx, "\n"); started <= 0; ntx = ntx + 1; end
    end
    always @(posedge clk100) if (txen1 || txd1 != 0) begin $display("ERREUR : émission sur le port B"); $finish; end
    always @(posedge clk16) if (dut.trap) begin
        $display("ERREUR : arrêt du processeur, pc=%h", dut.cpu.cpu.pc); $finish;
    end

    // ---------------------------------------------------------------- MCU simulé
    task mcu_frame(input typ, input [31:0] v, output [31:0] rd);
        integer k; reg [32:0] w;
        begin
            w = {typ, v}; rd = 0;
            sel0_n = 0; #400;
            for (k = 32; k >= 0; k = k - 1) begin
                mosi = w[k]; #190 sck = 1; #100 if (k < 32) rd = {rd[30:0], miso}; #90 sck = 0;
            end
            #200 sel0_n = 1; #400;
        end
    endtask
    reg [31:0] mdummy, r0f;
    task mcu_wr(input [31:0] a, input [31:0] d); begin mcu_frame(1, a & 32'h7fffffff, mdummy); mcu_frame(0, d, mdummy); end endtask
    task mcu_rd(input [31:0] a, output [31:0] d); begin mcu_frame(1, a | 32'h80000000, mdummy); mcu_frame(0, 0, d); end endtask
    integer fr;
    initial begin
        #500000;
        if (`SEL_POS >= 0) begin
            mcu_wr(32'h0E, 32'h0);                       // reg_init
            #500000 mcu_wr(32'h0E, (`SEL_POS << 14) | 32'h20000);
        end
`ifdef SEL_LATE
        #(`BOOT_NS + 2000000) mcu_wr(32'h0E, (`SEL_LATE << 14) | 32'h20000);
`endif
    end

    // ---------------------------------------------------------------- déroulement
    integer fj, before, t;
    initial begin
        $readmemh("rx.hex", rx);
        ftx = $fopen("tx.txt", "w"); fst = $fopen("txst.txt", "w");
        #(`BOOT_NS);                     // démarrage du firmware, choix du mode
        n = rx[pos] | rx[pos + 1] << 8;
        while (n != 0) begin
            pos = pos + 2;
            if (n == 16'hFFFF) begin     // pause : durée en dixièmes de milliseconde
                #(100000 * (rx[pos] | rx[pos + 1] << 8));
                pos = pos + 2;
            end else begin
                before = ntx;
                send_frame;
                // attendre la réponse (au plus 6 ms), puis un temps mort
                for (t = 0; t < 600 && ntx == before; t = t + 1) #10000;
                #300000;
                pos = pos + n;
            end
            n = rx[pos] | rx[pos + 1] << 8;
        end
        #(`TAIL_NS);                     // laisser tourner le travail périodique (échanges d'horloge)
        mcu_rd(32'h0F, r0f);
        fr = $fopen("r0f.txt", "w"); $fwrite(fr, "%08x\n", r0f); $fclose(fr);
        // lecture de la chaîne JTAG
        fj = $fopen("jtag.txt", "w");
        shift = 0; #100 drck = 1; #100 drck = 0; shift = 1;
        for (i = 0; i < 13312; i = i + 1) begin #50 $fwrite(fj, "%b", tdo); drck = 1; #50 drck = 0; end
        $fwrite(fj, "\n"); $fclose(fj); $fclose(ftx); $fclose(fst);
        $display("tb_top : %0d trames injectées, %0d émises", nsent, ntx);
        $finish;
    end
endmodule
