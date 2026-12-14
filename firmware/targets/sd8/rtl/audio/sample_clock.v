// Horloge d'échantillonnage : oscillateur numérique à 16 MHz.
//
// `tick` vaut 1 un cycle par échantillon, à la fréquence rate + trim / 16384 Hz (trim signé).
// Avec trim = 0 la fréquence est exactement rate, rapportée au quartz. Le pas de réglage vaut
// 1/16384 Hz, soit 0,0013 ppm à 48 kHz : c'est par lui que le firmware asservit le SD8 au
// maître d'horloge du réseau.
//
// `wclk` est le word clock fourni à la PLL CS2000 (qui le multiplie par 512 et filtre sa gigue,
// d'une période de 16 MHz ici). ctl[0] l'autorise ; ctl[1] le divise par 2, pour que la PLL
// reçoive toujours 44,1 ou 48 kHz quand le réseau tourne à 88,2 ou 96 kHz.
module sample_clock #(parameter CLK_HZ = 16000000)(
    input clk,
    input [17:0] rate, input [23:0] trim, input [1:0] ctl,
    output tick, output reg wclk = 0);

    localparam [39:0] FULL = 40'd16384 * CLK_HZ;
    reg [38:0] acc = 0;
    reg half = 0;
    wire [39:0] accn = {1'b0, acc} + {8'b0, rate, 14'b0} + {{16{trim[23]}}, trim};
    assign tick = accn >= FULL;
    wire [39:0] accw = accn - FULL;
    always @(posedge clk) begin
        acc <= tick ? accw[38:0] : accn[38:0];
        if (tick) half <= ~half;
        wclk <= ctl[0] & (ctl[1] ? half : ({1'b0, acc} < FULL / 2));
    end
endmodule
