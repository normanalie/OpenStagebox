// Gain and 48 V settings of the 16 inputs, as the S16's original controller holds them.
//
// Two sources, both read only, fill the same table {48 V, step[6:0]}:
//  - the frames of the controller to the input boards (P11), *<c>G<v>0<pp><f>#: c = 1 for inputs 1-8,
//    0 for 9-16; v = '0' + (~input & 7); pp = step in decimal; f = 1 with 48 V. The controller sends
//    all 16 of them when it starts, then only what changes. `known` has one bit per input seen;
//  - the console of the controller (question on U1RX, answer on U1TX), for an FPGA loaded while the
//    controller was already running: `ask` sends "r2000017c 40", the controller prints the 64 bytes
//    of its own table (16 words of 32 bits). `dump` is set only if the whole answer is exactly in the
//    expected form: 4 lines in order, 16 bytes each, steps 0 to 19, upper 24 bits of each word zero.
// `frames` counts the gain frames: the controller switches 48 V on one input at a time, so the table
// is only stable once the count has stopped.
module gain_watch #(parameter DIV = 417)(
    input clk,
    input p_stb, input [7:0] p_d,        // bytes heard on P11
    input c_stb, input [7:0] c_d,        // bytes heard on U1TX
    input ask, output tx,                // question to the console
    output reg [15:0] known = 0, output reg [7:0] frames = 0, output reg dump = 0,
    input [3:0] ra, output [7:0] rd);

    reg [7:0] tab [0:15];
    integer q;
    initial for (q = 0; q < 16; q = q + 1) tab[q] = 0;
    assign rd = tab[ra];

    // ---------------------------------------------------------------- frames to the input boards
    reg [3:0] pn = 0;                    // position in the frame
    reg pc = 0; reg [2:0] pv = 0; reg pt = 0; reg [3:0] pu = 0; reg pf = 0;
    wire pdig = p_d[7:4] == 4'h3 && p_d[3:0] <= 4'd9;
    wire pbit = p_d[7:1] == 7'h18;       // '0' or '1'
    reg pw = 0;
    always @(posedge clk) begin
        pw <= 0;
        if (p_stb) begin
            pn <= 0;
            if (p_d == "*") pn <= 1;
            else case (pn)
                4'd1: if (pbit) begin pc <= p_d[0]; pn <= 2; end
                4'd2: if (p_d == "G") pn <= 3;
                4'd3: if (p_d[7:3] == 5'b00110) begin pv <= p_d[2:0]; pn <= 4; end
                4'd4: if (p_d == "0") pn <= 5;
                4'd5: if (pbit) begin pt <= p_d[0]; pn <= 6; end
                4'd6: if (pdig) begin pu <= p_d[3:0]; pn <= 7; end
                4'd7: if (pbit) begin pf <= p_d[0]; pn <= 8; end
                4'd8: if (p_d == "#") pw <= 1;
                default: ;
            endcase
        end
    end
    wire [3:0] pa = {~pc, ~pv};
    wire [7:0] pdat = {pf, 2'b00, {1'b0, pu} + (pt ? 5'd10 : 5'd0)};

    // ---------------------------------------------------------------- answer of the console
    reg run = 0;                         // an answer is expected
    reg line = 0;                        // after the ':' of a line
    reg [1:0] cp = 0;                    // space, high digit, low digit
    reg [5:0] ci = 0;                    // byte number
    reg [3:0] ch = 0;
    reg [7:0] c1 = 0, c2 = 0;            // the two characters before
    wire [7:0] cf = c_d | {2'b00, c_d[6], 5'b0};      // letters in lower case: the console prints A to F
    wire cnum = cf[7:4] == 4'h3 && cf[3:0] <= 4'd9;
    wire clet = cf[7:3] == 5'b01100 && cf[2:0] != 0 && cf[2:0] != 7;          // a to f
    wire [3:0] cx = clet ? {1'b1, cf[2:0] + 3'd1} : cf[3:0];
    wire [7:0] cb = {ch, cx};
    // lines at 2000017C, 2000018C, 2000019C, 200001AC
    wire [7:0] cl = ci[5:4] == 0 ? "7" : ci[5:4] == 1 ? "8" : ci[5:4] == 2 ? "9" : "a";
    wire cok = ci[1:0] == 0 ? cb[6:0] <= 7'd19 : cb == 0;
    reg cw = 0; reg [3:0] ca = 0; reg [7:0] cdat = 0;
    always @(posedge clk) begin
        cw <= 0;
        if (ask) begin run <= 1; line <= 0; ci <= 0; dump <= 0; end
        else if (c_stb && run) begin
            c1 <= cf; c2 <= c1;
            if (!line) begin
                if (c_d == ":") begin
                    cp <= 0;
                    line <= c1 == "c" && (c2 == cl || c2 == "7");
                    if (c2 != cl) ci <= 0;               // out of order, or a new answer
                end
            end else begin
                cp <= cp + 1'b1;
                if (cp == 0) begin if (c_d != " ") begin line <= 0; ci <= 0; end end
                else if (!(cnum || clet)) begin line <= 0; ci <= 0; end
                else if (cp == 1) ch <= cx;
                else begin
                    cp <= 0;
                    if (!cok) begin line <= 0; ci <= 0; end
                    else begin
                        ci <= ci + 1'b1;
                        if (ci[1:0] == 0) begin cw <= 1; ca <= ci[5:2]; cdat <= cb; end
                        if (ci[3:0] == 4'd15) line <= 0;
                        if (ci == 6'd63) begin dump <= 1; run <= 0; end
                    end
                end
            end
        end
    end

    // One write port. The controller is a single loop that waits for each of its characters: it never
    // sends a gain frame while it prints, so the two sources cannot fall in the same cycle.
    always @(posedge clk) begin
        if (pw || cw) tab[pw ? pa : ca] <= pw ? pdat : cdat;
        if (pw) begin known[pa] <= 1'b1; frames <= frames + 1'b1; end
    end

    // ---------------------------------------------------------------- question
    // A first carriage return empties what the console may have received before; "r2000017c 40": 64
    // bytes from the table, in the RAM of the controller's program 3.1. It only reads.
    localparam N = 14;
    wire [8*N-1:0] msg = {8'h0D, "r2000017c 40", 8'h0D};
    reg [3:0] tn = 0;                    // characters left
    reg [3:0] tb = 0;                    // bits left in the current one
    reg [9:0] tt = 0;
    reg [8:0] ts = 9'h1FF;
    assign tx = ts[0];
    wire [7:0] tc = msg >> {tn - 4'd1, 3'b000};
    always @(posedge clk) begin
        if (ask) tn <= N;
        else if (tt != 0) tt <= tt - 1'b1;
        else if (tb != 0) begin tb <= tb - 1'b1; ts <= {1'b1, ts[8:1]}; tt <= DIV - 1; end
        else if (tn != 0) begin ts <= {tc, 1'b0}; tb <= 4'd10; tn <= tn - 1'b1; tt <= DIV - 1; end
    end
endmodule
