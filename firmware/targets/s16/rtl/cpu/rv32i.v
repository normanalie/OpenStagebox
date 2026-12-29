// Petit processeur RV32I à plusieurs cycles (3 à 4 par instruction), sans interruptions ni CSR.
// Interface mémoire du type de celle de PicoRV32 (mem_valid / mem_ready), pour pouvoir le
// remplacer par ce cœur sans toucher au reste : une transaction dure tant que mem_valid vaut 1
// et se termine au cycle où mem_ready vaut 1 ; mem_wstrb != 0 pour une écriture.
// ECALL, EBREAK et tout code inconnu arrêtent le processeur (`trap` à 1 jusqu'au reset).
module rv32i #(parameter RESET_PC = 32'h0)(
    input clk, input resetn, output reg trap = 0,
    output reg mem_valid = 0, output reg mem_instr = 0,
    output reg [31:0] mem_addr = 0, output reg [31:0] mem_wdata = 0, output reg [3:0] mem_wstrb = 0,
    input [31:0] mem_rdata, input mem_ready);

    localparam FETCH = 0, EXEC = 1, MEM = 2, HALT = 3;
    reg [1:0] state = FETCH;
    reg [31:0] pc = RESET_PC, ir = 0;
    reg [31:0] x [0:31];
    integer q;
    initial for (q = 0; q < 32; q = q + 1) x[q] = 0;

    wire [6:0] op = ir[6:0];
    wire [4:0] rd = ir[11:7], rs1 = ir[19:15], rs2 = ir[24:20];
    wire [2:0] f3 = ir[14:12];
    wire [31:0] a = x[rs1], b = x[rs2];          // x[0] n'est jamais écrit : il vaut toujours 0
    wire [31:0] imm_i = {{20{ir[31]}}, ir[31:20]};
    wire [31:0] imm_s = {{20{ir[31]}}, ir[31:25], ir[11:7]};
    wire [31:0] imm_b = {{19{ir[31]}}, ir[31], ir[7], ir[30:25], ir[11:8], 1'b0};
    wire [31:0] imm_u = {ir[31:12], 12'b0};
    wire [31:0] imm_j = {{11{ir[31]}}, ir[31], ir[19:12], ir[20], ir[30:21], 1'b0};

    wire is_op = op == 7'b0110011, is_opi = op == 7'b0010011;
    wire [31:0] o2 = is_op ? b : imm_i;
    wire [4:0] sh = o2[4:0];
    wire lt = $signed(a) < $signed(o2), ltu = a < o2;
    reg [31:0] alu;
    always @* case (f3)
        3'd0: alu = (is_op && ir[30]) ? a - o2 : a + o2;
        3'd1: alu = a << sh;
        3'd2: alu = {31'b0, lt};
        3'd3: alu = {31'b0, ltu};
        3'd4: alu = a ^ o2;
        3'd5: alu = ir[30] ? $unsigned($signed(a) >>> sh) : a >> sh;
        3'd6: alu = a | o2;
        default: alu = a & o2;
    endcase

    wire blt = $signed(a) < $signed(b), bltu = a < b;
    reg take;
    always @* case (f3)
        3'd0: take = a == b;
        3'd1: take = a != b;
        3'd4: take = blt;
        3'd5: take = !blt;
        3'd6: take = bltu;
        3'd7: take = !bltu;
        default: take = 0;
    endcase

    wire [31:0] pc4 = pc + 32'd4;
    wire [31:0] la = a + imm_i, sa = a + imm_s;
    reg [1:0] lo = 0;                    // deux bits bas de l'adresse d'un chargement
    wire [31:0] sv = mem_rdata >> {lo, 3'b000};
    reg [31:0] lv;
    always @* case (f3)
        3'd0: lv = {{24{sv[7]}}, sv[7:0]};
        3'd1: lv = {{16{sv[15]}}, sv[15:0]};
        3'd4: lv = {24'b0, sv[7:0]};
        3'd5: lv = {16'b0, sv[15:0]};
        default: lv = sv;
    endcase

    reg wr; reg [31:0] wv;               // écriture du registre rd
    always @(posedge clk) if (wr && rd != 0) x[rd] <= wv;

    always @* begin
        wr = 0; wv = alu;
        if (state == EXEC) case (op)
            7'b0110111: begin wr = 1; wv = imm_u; end                 // LUI
            7'b0010111: begin wr = 1; wv = pc + imm_u; end            // AUIPC
            7'b1101111, 7'b1100111: begin wr = 1; wv = pc4; end       // JAL, JALR
            7'b0110011, 7'b0010011: begin wr = 1; wv = alu; end       // calcul
            default: ;
        endcase
        if (state == MEM && mem_ready && mem_wstrb == 0) begin wr = 1; wv = lv; end
    end

    always @(posedge clk) begin
        if (!resetn) begin
            state <= FETCH; pc <= RESET_PC; mem_valid <= 0; mem_wstrb <= 0; trap <= 0; mem_instr <= 0;
        end else case (state)
            FETCH: begin
                mem_valid <= 1; mem_instr <= 1; mem_addr <= pc; mem_wstrb <= 0;
                if (mem_valid && mem_ready) begin
                    ir <= mem_rdata; mem_valid <= 0; mem_instr <= 0; state <= EXEC;
                end
            end
            EXEC: begin
                state <= FETCH; pc <= pc4;
                case (op)
                    7'b0110111, 7'b0010111, 7'b0110011, 7'b0010011: ;
                    7'b1101111: pc <= pc + imm_j;
                    7'b1100111: pc <= {la[31:1], 1'b0};
                    7'b1100011: if (take) pc <= pc + imm_b;
                    7'b0000011: begin                                 // chargement
                        mem_valid <= 1; mem_addr <= {la[31:2], 2'b00}; mem_wstrb <= 0; lo <= la[1:0];
                        state <= MEM;
                    end
                    7'b0100011: begin                                 // rangement
                        mem_valid <= 1; mem_addr <= {sa[31:2], 2'b00};
                        mem_wdata <= b << {sa[1:0], 3'b000};
                        mem_wstrb <= (f3 == 0 ? 4'b0001 : f3 == 1 ? 4'b0011 : 4'b1111) << sa[1:0];
                        state <= MEM;
                    end
                    7'b0001111: ;                                     // FENCE : sans effet
                    default: begin trap <= 1; state <= HALT; end
                endcase
            end
            MEM: if (mem_ready) begin mem_valid <= 0; mem_wstrb <= 0; state <= FETCH; end
            default: ;
        endcase
    end
endmodule
