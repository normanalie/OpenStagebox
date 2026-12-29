`timescale 1ns/1ps
// Bench of gain_watch.v behind the real serial receivers (uart_log.v): frames to the input boards,
// question sent to the console, dump of the controller's table, and the answers that must be refused.
module tb;
    parameter DIV = 20;                  // baud divider of the main part; the question is also timed at 417
    reg clk = 0; always #31.25 clk = ~clk;
    reg p = 1, c = 1, ask = 0; reg [3:0] ra = 0;
    wire ps, cs, tx, dump; wire [7:0] pd, cd, rd, frames; wire [15:0] known;
    uart_log #(.DIV(DIV)) up (.clk(clk), .rx(p), .ptr(), .ferr(), .ra(8'd0), .rd(), .stb(ps), .d(pd));
    uart_log #(.DIV(DIV)) uc (.clk(clk), .rx(c), .ptr(), .ferr(), .ra(8'd0), .rd(), .stb(cs), .d(cd));
    gain_watch #(.DIV(DIV)) dut (.clk(clk), .p_stb(ps), .p_d(pd), .c_stb(cs), .c_d(cd), .ask(ask), .tx(tx),
                                 .known(known), .frames(frames), .dump(dump), .ra(ra), .rd(rd));
    wire tx417;
    reg first = 1; always @(posedge clk) if (ask) first <= 0;     // one question only at this speed
    gain_watch real_baud (.clk(clk), .p_stb(1'b0), .p_d(8'd0), .c_stb(1'b0), .c_d(8'd0), .ask(ask & first), .tx(tx417),
                          .known(), .frames(), .dump(), .ra(4'd0), .rd());
    localparam real BIT = 62.5 * DIV;
    integer errors = 0, i, k;
    task check(input ok, input [8*60-1:0] what);
        if (!ok) begin errors = errors + 1; $display("FAUX : %0s (known %h, frames %0d, dump %b)", what, known, frames, dump); end
        else $display("  %0s : conforme", what);
    endtask
    task sendp(input [7:0] b); integer n; begin p = 0; #BIT; for (n = 0; n < 8; n = n + 1) begin p = b[n]; #BIT; end p = 1; #BIT; end endtask
    task sendc(input [7:0] b); integer n; begin c = 0; #BIT; for (n = 0; n < 8; n = n + 1) begin c = b[n]; #BIT; end c = 1; #BIT; end endtask
    task strp(input [8*9-1:0] s); integer n; for (n = 8; n >= 0; n = n - 1) if (s[8*n +: 8] != 0) sendp(s[8*n +: 8]); endtask
    task strc(input [8*20-1:0] s); integer n; for (n = 19; n >= 0; n = n - 1) if (s[8*n +: 8] != 0) sendc(s[8*n +: 8]); endtask
    // frame of the controller for input n (0-15)
    task frame(input integer n, input integer step, input ph);
        begin sendp("*"); sendp(n < 8 ? "1" : "0"); sendp("G"); sendp("0" + (~n & 7)); sendp("0");
              sendp("0" + step / 10); sendp("0" + step % 10); sendp(ph ? "1" : "0"); sendp("#"); end
    endtask
    function [7:0] hex(input [3:0] v); hex = v < 10 ? "0" + v : "A" + v - 10; endfunction
    reg [31:0] w [0:15];                 // table of the controller
    // what the console prints: echo, then 4 lines; stop: number of characters of the dump really sent
    task answer(input integer stop, input integer skipline);
        integer n, a, m, x; reg [7:0] v;
        begin
            strc("?"); sendc(13); sendc(10); strc("r2000017c 40"); sendc(13); sendc(10);
            x = 0;
            for (n = 0; n < 64; n = n + 1) if (n / 16 != skipline) begin
                if (n % 16 == 0) begin
                    a = 32'h2000017C + n;
                    for (m = 7; m >= 0; m = m - 1) if (x < stop) begin sendc(hex(a >> (4 * m))); x = x + 1; end
                    if (x < stop) begin sendc(":"); x = x + 1; end
                end
                v = w[n / 4] >> (8 * (n % 4));
                if (x < stop) begin sendc(" "); sendc(hex(v[7:4])); sendc(hex(v[3:0])); x = x + 3; end
                if (n % 16 == 15 && x < stop) begin sendc(13); sendc(10); x = x + 2; end
            end
        end
    endtask
    // receiver of the question, at both speeds
    reg [8*14-1:0] q = 0, q417 = 0; integer nq = 0, nq417 = 0;
    reg [7:0] b1, b2;
    always begin @(negedge tx); #(BIT * 1.5); for (k = 0; k < 8; k = k + 1) begin b1[k] = tx; #BIT; end
                 if (tx !== 1) errors = errors + 1; q = {q, b1}; nq = nq + 1; end
    integer k2;
    always begin @(negedge tx417); #(26041.7 * 1.5); for (k2 = 0; k2 < 8; k2 = k2 + 1) begin b2[k2] = tx417; #26041.7; end
                 if (tx417 !== 1) errors = errors + 1; q417 = {q417, b2}; nq417 = nq417 + 1; end
    task doask; begin @(negedge clk) ask = 1; @(negedge clk) ask = 0; end endtask
    reg good;
    task table_is; begin good = 1; for (i = 0; i < 16; i = i + 1) begin ra = i; #100 if (rd !== w[i][7:0]) begin good = 0; $display("  entrée %0d : %h, attendu %h", i + 1, rd, w[i]); end end end endtask

    initial begin
        for (i = 0; i < 16; i = i + 1) w[i] = (i * 5 % 20) | (i % 3 == 1 ? 8'h80 : 0);
        #10000;
        // frames of the start, then what must not be taken for one
        strp("*0R:W018B"); strp("#*1R:W018"); strp("B#");
        check(known == 0 && frames == 0, "trames d'initialisation ignorées");
        for (i = 0; i < 15; i = i + 1) frame(i, w[i][6:0], 0);
        check(known == 16'h7fff && frames == 15, "15 entrées vues, la 16e manque");
        frame(15, w[15][6:0], 0);
        for (i = 0; i < 16; i = i + 1) if (w[i][7]) frame(i, w[i][6:0], 1);
        table_is; check(known == 16'hffff && frames == 21 && good, "16 trames, puis 48 V : table exacte");
        strp("*1G70050"); strp("*1G70A50#"); strp("*1G71050#"); strp("*2G70050#"); strp("*1G70052#"); strp("*1G8005");
        strp("0#"); sendp("#");
        table_is; check(frames == 21 && good, "trames mal formées ignorées");
        frame(0, 19, 1); ra = 0; #100 check(rd == 8'h93 && frames == 22, "IN 1 au pas 19 avec 48 V");

        // console
        check(nq == 0 && tx === 1, "aucune question sans demande");
        doask; #(BIT * 14 * 12);
        check(nq == 14 && q == {8'h0D, "r2000017c 40", 8'h0D}, "question : lecture de 64 octets, rien d'autre");
        for (i = 0; i < 16; i = i + 1) w[i] = (19 - i) | (i % 4 == 0 ? 8'h80 : 0);
        answer(1000, 9); table_is; check(dump && good, "réponse de la console : table exacte");
        frame(2, 1, 0); w[2] = 1; table_is; check(dump && good, "façade réglée après la réponse : suivie");
        doask; #100 check(!dump, "nouvelle question : réponse précédente oubliée");
        answer(120, 9); check(!dump, "réponse coupée : refusée");
        answer(1000, 9); table_is; check(dump && good, "réponse entière après une coupée : acceptée");
        doask; answer(1000, 1); check(!dump, "ligne manquante : refusée");
        doask; w[5] = 20; answer(1000, 9); check(!dump, "pas 20, impossible : refusé");
        doask; w[5] = 32'h00010005; answer(1000, 9); check(!dump, "mot qui n'est pas un réglage : refusé");
        w[5] = 5; doask; strc("PM write data #64 at"); strc(": 01 02"); answer(1000, 9); table_is;
        check(dump && good, "autre message avant la réponse : sans effet");
        answer(1000, 9);
        #5000000 check(nq417 == 14 && q417 == {8'h0D, "r2000017c 40", 8'h0D}, "question à 38 400 bauds");
        if (errors) $display("ECHEC : %0d", errors); else $display("OK");
        $finish;
    end
endmodule
