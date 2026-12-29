`timescale 1ns/1ps
// Banc d'essai du MAC : la file d'émission est rebouclée sur la file de réception.
// Vérifie le filtrage (destination, EtherType, audio écarté), les longueurs, le contenu,
// la date d'arrivée et le comportement file pleine. RXLW : taille des cases de la file de
// réception (9 : 2 Ko, 8 : 1 Ko), passée par -DRXLW=8.
`ifndef RXLW
`define RXLW 9
`endif
module tb_mac;
    reg clk = 0; always #5 clk = ~clk;
    reg cclk = 0; always #31.25 cclk = ~cclk;
    reg tgl = 0; always @(posedge clk) tgl <= ~tgl;
    reg [31:0] st = 0; always @(posedge cclk) st <= st + 1;

    reg we = 0, send = 0, pop = 0; reg [8:0] waddr = 0, raddr = 0; reg [31:0] wdata = 0; reg [10:0] slen = 0;
    wire busy, txen, avail; wire [1:0] txd; wire [10:0] len; wire [31:0] rdata, ts;
    wire [15:0] n_sent, n_good, n_bad, n_lost;
    eth_txq tx (.cclk(cclk), .we(we), .waddr(waddr), .wdata(wdata), .send(send), .len(slen), .stamp(10'd0), .busy(busy), .mt(32'd0), .mtt(1'b0), .hold(1'b0), .idle(),
                .clk(clk), .en(tgl), .txen(txen), .txd(txd), .n_sent(n_sent));
    wire #13 ldv = txen; wire [1:0] #13 ld = txd;
    eth_rxq #(.LG(2), .LW(`RXLW)) rx (.clk(clk), .en(tgl), .dv(ldv), .d(ld), .mac(48'h060504030201),
                .n_good(n_good), .n_bad(n_bad), .n_lost(n_lost),
                .cclk(cclk), .st(st), .avail(avail), .len(len), .ts(ts),
                .raddr(raddr), .rdata(rdata), .pop(pop));

    reg [7:0] f [0:2047];
    integer i, errors = 0, lost0 = 0;
    task put(input integer n);           // envoie les n premiers octets de f
        begin
            for (i = 0; i < n; i = i + 4) begin
                @(posedge cclk); we <= 1; waddr <= i / 4; wdata <= {f[i+3], f[i+2], f[i+1], f[i]};
            end
            @(posedge cclk); we <= 0; send <= 1; slen <= n;
            @(posedge cclk); send <= 0;
            repeat (4) @(posedge cclk);
            while (busy) @(posedge cclk);
            repeat (40) @(posedge cclk);
        end
    endtask
    task hdr(input [47:0] dst, input tag, input [7:0] opcode);
        integer p;
        begin
            for (i = 0; i < 2048; i = i + 1) f[i] = i * 7 + 3;
            for (i = 0; i < 6; i = i + 1) f[i] = dst >> (8 * i);
            p = 12;
            if (tag) begin f[12] = 8'h81; f[13] = 8'h00; f[14] = 8'hE0; f[15] = 8'h00; p = 16; end
            f[p] = 8'h89; f[p+1] = 8'h08; f[p+2+10] = opcode;
        end
    endtask
    task expect_frame(input integer n);
        reg [31:0] w;
        begin
            if (!avail) begin $display("ERREUR : trame de %0d octets absente", n); errors = errors + 1; end
            else begin
                if (len != (n < 60 ? 60 : n)) begin $display("ERREUR : longueur %0d au lieu de %0d", len, n); errors = errors + 1; end
                for (i = 0; i < n; i = i + 4) begin
                    @(posedge cclk); raddr <= i / 4; @(posedge cclk); @(posedge cclk);
                    w = {f[i+3], f[i+2], f[i+1], f[i]};
                    if (i + 4 <= n && rdata !== w) begin
                        $display("ERREUR : mot %0d = %h au lieu de %h", i / 4, rdata, w); errors = errors + 1;
                    end
                end
                if (st - ts > 2000) begin $display("ERREUR : date %0d trop ancienne (%0d)", ts, st); errors = errors + 1; end
                @(posedge cclk); pop <= 1; @(posedge cclk); pop <= 0; repeat (6) @(posedge cclk);
            end
        end
    endtask
    task expect_none;
        begin
            if (avail) begin $display("ERREUR : trame inattendue (%0d octets)", len); errors = errors + 1;
                @(posedge cclk); pop <= 1; @(posedge cclk); pop <= 0; repeat (6) @(posedge cclk); end
        end
    endtask

    initial begin
        #1000;
        hdr(48'hFFFFFFFFFFFF, 0, 8'h06); put(100); expect_frame(100);   // diffusion
        hdr(48'h060504030201, 0, 8'h05); put(64);  expect_frame(64);    // à nous
        hdr(48'h060504030201, 0, 8'h05); put(61);  expect_frame(61);    // longueur non multiple de 4
        hdr(48'h060504030201, 0, 8'h02); put(40);  expect_frame(40);    // courte : complétée à 60
        hdr(48'h060504030201, 1, 8'h01); put(120); expect_frame(120);   // étiquette 802.1Q
        hdr(48'h060504030299, 0, 8'h05); put(100); expect_none;         // pas pour nous
        hdr(48'hFFFFFFFFFFFF, 0, 8'h00); put(1058); expect_none;        // audio
        hdr(48'hFFFFFFFFFFFF, 1, 8'h00); put(200); expect_none;         // audio étiqueté
        hdr(48'hFFFFFFFFFFFF, 0, 8'h06); f[12] = 8'h08; f[13] = 8'h00; put(100); expect_none;  // IPv4
        if (`RXLW >= 9) begin
            hdr(48'hFFFFFFFFFFFF, 0, 8'h1e); put(1514); expect_frame(1514); // trame maximale
        end else begin
            // cases de 1 Ko : 1016 octets (1020 avec le FCS) tiennent, 1017 sont perdus et comptés
            hdr(48'hFFFFFFFFFFFF, 0, 8'h1e); put(1016); expect_frame(1016);
            hdr(48'hFFFFFFFFFFFF, 0, 8'h1e); put(1017); expect_none;
            put(1514); expect_none;
            if (n_lost != 2) begin $display("ERREUR : %0d trames trop longues comptées au lieu de 2", n_lost); errors = errors + 1; end
            hdr(48'hFFFFFFFFFFFF, 0, 8'h1e); put(600); expect_frame(600);   // la file repart
        end
        // file pleine : 5 trames sans lecture, la 5e est perdue
        hdr(48'hFFFFFFFFFFFF, 0, 8'h06);
        lost0 = n_lost;
        put(70); put(71); put(72); put(73); put(74);
        if (n_lost != lost0 + 1) begin $display("ERREUR : %0d trames perdues au lieu de 1", n_lost - lost0); errors = errors + 1; end
        expect_frame(70); expect_frame(71); expect_frame(72); expect_frame(73); expect_none;
        if (n_bad != 0) begin $display("ERREUR : %0d CRC faux", n_bad); errors = errors + 1; end
        $display("tb_mac : %0d trames émises, %0d reçues, %0d erreurs", n_sent, n_good, errors);
        if (errors == 0) $display("OK"); else $display("ECHEC");
        $finish;
    end
endmodule
