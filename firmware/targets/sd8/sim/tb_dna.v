`timescale 1ns/1ps
// Banc du lecteur de Device DNA (rtl/dna.v) : la valeur du modèle doit être relue telle quelle,
// et `done` ne doit jamais monter quand le DNA est absent. Imprime OK ou FAUX.
module tb_dna;
    reg clk = 0; always #31.25 clk = ~clk;
    wire [56:0] d1, d2; wire ok1, ok2;
    dna_read #(.SIM_DNA(57'h1c0ffee12345678)) a (.clk(clk), .dna(d1), .done(ok1));
    dna_read #(.SIM_DNA(57'h1c0ffee12345678), .SIM_ABSENT(1)) b (.clk(clk), .dna(d2), .done(ok2));
    initial begin
        #200000;                         // 200 µs : la lecture en prend environ 60
        if (ok1 && d1 == 57'h1c0ffee12345678 && !ok2) $display("OK");
        else $display("FAUX : terminé %b, lu %h, absent terminé %b", ok1, d1, ok2);
        $finish;
    end
endmodule
