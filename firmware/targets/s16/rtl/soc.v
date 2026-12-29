// Système autour du processeur : mémoire, compteurs de temps, accès aux files Ethernet,
// console de mise au point. Tout est dans le domaine `clk` (16 MHz).
//
// Carte mémoire (détail dans fw/hal.h, qui doit rester en accord avec ce fichier) :
//   0x00000000  ROM, 20 Ko, programme et constantes (fw.hex pour les 16 premiers Ko, fw1.hex
//               pour les 4 suivants, un mot de 32 bits par ligne, cherchés dans le dossier de
//               compilation)
//   0x00010000  RAM, 8 Ko, données et pile (à zéro au démarrage)
//   0x80000000  registres
//   0x80010000  trame reçue en cours (lecture seule, 2048 octets)
//   0x80020000  trame à émettre (écriture seule, 2048 octets)
//   0x80030000  boîte auxiliaire du MCU, 16 mots (écriture seule) ;
//   0x80030040  8 registres écrits par JTAG (USER2), lecture seule
module soc #(parameter CLK_HZ = 16000000)(
    input clk, input resetn, output trap,
    // file de réception
    input rx_avail, input [10:0] rx_len, input [31:0] rx_ts,
    output [8:0] rx_addr, input [31:0] rx_data, output reg rx_pop = 0,
    // file d'émission
    output tx_we, output [8:0] tx_addr, output [31:0] tx_data,
    output reg tx_send = 0, output reg [10:0] tx_len = 0, output reg [9:0] tx_stamp = 0, input tx_busy,
    // divers
    output reg [47:0] mac = 0, output reg [31:0] st = 0,
    input [1:0] link, input [31:0] counters, input [31:0] mcu_r0e,
    output reg [127:0] dbg = 0,
    // horloge audio : word clock vers la PLL, réglage fin, mesure de la PLL
    output wclk, output reg [23:0] trim = 0, output reg [1:0] clkctl = 0, input [31:0] pll_mon,
    // bloc audio : registres 0x80 à 0xFC (voir rtl/audio/audio.v)
    output tick_o, output aud_we, output aud_re, output [4:0] aud_a, output [31:0] aud_wd,
    input [31:0] aud_rd,
    // boîte auxiliaire du MCU (préamplis), registres JTAG, convertisseurs
    output mb_we, output [3:0] mb_a, output [31:0] mb_wd, output reg mb_go = 0,
    input mb_full, input [15:0] mb_acks, input [255:0] jregs, input [15:0] adda_frames,
    output reg mcu_run = 0,
    // sélecteur de sorties (écritures du registre 0x0E du MCU), Device DNA, motifs des LED
    input [15:0] mcu_r0e_n, input [56:0] dna, input dna_done, output reg [3:0] led = 0,
    // VU-mètre de façade : motif des 8 LED (rtl/front_meter.v)
    output reg [7:0] fmeter = 0,
    // réglages des préamplis tenus par le MCU (rtl/mcu/gain_watch.v)
    output reg pg_ask = 0, output reg [3:0] pg_ra = 0, input [7:0] pg_rd, input [24:0] pg_seen,
    // console : mémoire de 1024 caractères relue par JTAG
    output reg [15:0] con_count = 0, input con_clk, input [9:0] con_ra, output [7:0] con_rd);

    wire mem_valid, mem_instr, mem_ready;
    wire [31:0] mem_addr, mem_wdata;
    wire [3:0] mem_wstrb;
    reg [31:0] mem_rdata;
    rv32i cpu (.clk(clk), .resetn(resetn), .trap(trap), .mem_valid(mem_valid), .mem_instr(mem_instr),
               .mem_addr(mem_addr), .mem_wdata(mem_wdata), .mem_wstrb(mem_wstrb),
               .mem_rdata(mem_rdata), .mem_ready(mem_ready));

    // Une transaction dure deux cycles : l'adresse au premier, la donnée et mem_ready au second.
    reg ready = 0;
    always @(posedge clk) ready <= mem_valid && !ready;
    assign mem_ready = ready;
    wire first = mem_valid && !ready;
    wire wr = first && mem_wstrb != 0;

    wire sel_rom = mem_addr[31:16] == 16'h0000;
    wire sel_ram = mem_addr[31:16] == 16'h0001;
    wire sel_reg = mem_addr[31:16] == 16'h8000;
    wire sel_rx  = mem_addr[31:16] == 16'h8001;
    wire sel_tx  = mem_addr[31:16] == 16'h8002;
    wire sel_aux = mem_addr[31:16] == 16'h8003;
    assign mb_we = wr && sel_aux && !mem_addr[6];
    assign mb_a = mem_addr[5:2];
    assign mb_wd = mem_wdata;
    wire [255:0] jsh = jregs >> {mem_addr[4:2], 5'b0};

    // ---------------------------------------------------------------- ROM du programme
    // En blocs RAM : 16 Ko (8 blocs) puis 4 Ko (2 blocs), choisis par le bit 14 de l'adresse ;
    // deux mémoires de tailles en puissance de 2 pour que XST n'en arrondisse aucune. Elle a
    // longtemps été en logique (environ 500 LUT par Ko, la moitié du FPGA) parce que le contenu
    // initial d'un bloc RAM ne se compresse pas dans le bitstream : l'image dépassait alors la
    // limite du bootloader, levée depuis par tools/flashing/sd8_flash.py (docs/hardware/behringer/sd8/flash-memory.md).
    (* rom_style = "block" *) reg [31:0] rom [0:4095];
    (* rom_style = "block" *) reg [31:0] rom1 [0:1023];
    initial $readmemh("fw.hex", rom);
    initial $readmemh("fw1.hex", rom1);
    reg [31:0] rom_q = 0, rom1_q = 0;
    reg rom_hi = 0;
    always @(posedge clk) begin
        rom_q <= rom[mem_addr[13:2]];
        rom1_q <= rom1[mem_addr[11:2]];
        rom_hi <= mem_addr[14];
    end

    // ---------------------------------------------------------------- RAM (4 voies d'un octet)
    // 8 Ko : 4 blocs. La ROM a pris les 4 blocs qu'elle avait en trop (2 rendus).
    reg [7:0] m0 [0:2047];
    reg [7:0] m1 [0:2047];
    reg [7:0] m2 [0:2047];
    reg [7:0] m3 [0:2047];
    wire [10:0] ra = mem_addr[12:2];
    reg [31:0] ram_q = 0;
    always @(posedge clk) begin
        if (wr && sel_ram && mem_wstrb[0]) m0[ra] <= mem_wdata[7:0];
        if (wr && sel_ram && mem_wstrb[1]) m1[ra] <= mem_wdata[15:8];
        if (wr && sel_ram && mem_wstrb[2]) m2[ra] <= mem_wdata[23:16];
        if (wr && sel_ram && mem_wstrb[3]) m3[ra] <= mem_wdata[31:24];
        ram_q <= {m3[ra], m2[ra], m1[ra], m0[ra]};
    end

    // ---------------------------------------------------------------- temps
    // ms : millisecondes depuis le reset. st : compteur d'échantillons à la fréquence `rate`.
    reg [31:0] ms = 0; reg [15:0] msdiv = 0;
    reg [31:0] rate = 48000;
    wire tick;
    sample_clock #(.CLK_HZ(CLK_HZ)) sc (.clk(clk), .rate(rate[17:0]), .trim(trim), .ctl(clkctl),
                                        .tick(tick), .wclk(wclk));
    always @(posedge clk) begin
        if (msdiv == CLK_HZ / 1000 - 1) begin msdiv <= 0; ms <= ms + 1'b1; end
        else msdiv <= msdiv + 1'b1;
        if (tick) st <= st + 1'b1;
    end

    assign tick_o = tick;
    wire sel_aud = sel_reg && mem_addr[7];
    assign aud_we = wr && sel_aud;
    assign aud_re = first && sel_aud && mem_wstrb == 0;
    assign aud_a = mem_addr[6:2];
    assign aud_wd = mem_wdata;

    // ---------------------------------------------------------------- files Ethernet
    assign rx_addr = mem_addr[10:2];
    assign tx_we = wr && sel_tx;
    assign tx_addr = mem_addr[10:2];
    assign tx_data = mem_wdata;

    // ---------------------------------------------------------------- console
    reg [7:0] con [0:1023];
    integer q;
    initial for (q = 0; q < 1024; q = q + 1) con[q] = 0;
    // lecture synchrone dans le domaine JTAG (DRCK1) : la console tient dans un bloc RAM au lieu
    // d'un millier de LUT ; top.v présente l'adresse du bit suivant pour compenser le cycle.
    reg [7:0] con_q = 0;
    always @(posedge con_clk) con_q <= con[con_ra];
    assign con_rd = con_q;
    wire con_we = wr && sel_reg && mem_addr[7:2] == 6'd0;

    // ---------------------------------------------------------------- registres
    reg [31:0] reg_q = 0;
    reg [1:0] lk1 = 0, lk2 = 0;
    always @(posedge clk) begin
        lk1 <= link; lk2 <= lk1;
        rx_pop <= 0; tx_send <= 0; mb_go <= 0; pg_ask <= 0;
        if (con_we) begin con[con_count[9:0]] <= mem_wdata[7:0]; con_count <= con_count + 1'b1; end
        if (wr && sel_reg) case (mem_addr[7:2])
            6'd2: rate <= mem_wdata;
            6'd4: rx_pop <= 1;
            6'd6: begin tx_send <= 1; tx_len <= mem_wdata[10:0]; tx_stamp <= {mem_wdata[31], mem_wdata[24:16]}; end
            6'd7: mac[31:0] <= mem_wdata;
            6'd8: mac[47:32] <= mem_wdata[15:0];
            6'd9: dbg[31:0] <= mem_wdata;
            6'd10: dbg[63:32] <= mem_wdata;
            6'd11: dbg[95:64] <= mem_wdata;
            6'd12: dbg[127:96] <= mem_wdata;
            6'd16: trim <= mem_wdata[23:0];
            6'd17: clkctl <= mem_wdata[1:0];
            6'd20: mb_go <= mem_wdata[0];
            6'd22: mcu_run <= mem_wdata[0];
            6'd24: led <= mem_wdata[3:0];
            6'd27: fmeter <= mem_wdata[7:0];
            6'd28: pg_ask <= 1;
            6'd29: pg_ra <= mem_wdata[3:0];
            default: ;
        endcase
        case (mem_addr[7:2])
            6'd1: reg_q <= ms;
            6'd2: reg_q <= st;
            6'd3: reg_q <= {22'b0, rx_avail, tx_busy, 6'b0, lk2};
            6'd4: reg_q <= {rx_avail, 20'b0, rx_len};
            6'd5: reg_q <= rx_ts;
            6'd6: reg_q <= {31'b0, tx_busy};
            6'd7: reg_q <= mac[31:0];
            6'd8: reg_q <= {16'b0, mac[47:32]};
            6'd13: reg_q <= counters;
            6'd14: reg_q <= mcu_r0e;
            6'd15: reg_q <= rate;
            6'd16: reg_q <= {{8{trim[23]}}, trim};
            6'd17: reg_q <= {30'b0, clkctl};
            6'd18: reg_q <= pll_mon;
            6'd20: reg_q <= {mb_acks, 15'b0, mb_full};
            6'd21: reg_q <= {16'b0, adda_frames};
            6'd22: reg_q <= {31'b0, mcu_run};
            6'd23: reg_q <= {16'b0, mcu_r0e_n};
            6'd24: reg_q <= {28'b0, led};
            6'd25: reg_q <= dna[31:0];
            6'd26: reg_q <= {dna_done, 6'b0, dna[56:32]};
            6'd27: reg_q <= {24'b0, fmeter};
            6'd28: reg_q <= {7'b0, pg_seen};
            6'd29: reg_q <= {24'b0, pg_rd};
            default: reg_q <= 32'h0;
        endcase
    end

    always @* begin
        if (sel_rom) mem_rdata = rom_hi ? rom1_q : rom_q;
        else if (sel_ram) mem_rdata = ram_q;
        else if (sel_rx) mem_rdata = rx_data;
        else if (sel_aud) mem_rdata = aud_rd;
        else if (sel_aux) mem_rdata = jsh[31:0];
        else mem_rdata = reg_q;
    end
endmodule
