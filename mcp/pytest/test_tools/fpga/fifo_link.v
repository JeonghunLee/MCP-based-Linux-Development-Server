// The side of the FPGA for the synchronous FIFO of an FT2232H. clk are the 60 MHz of the adapter (CLKOUT).
// A byte is transferred at a rising edge at which rd_n and rxf_n, or wr_n and txe_n, are both low.
// data_in and data_out are the same eight pins. The file for a real FPGA connects them: assign data = oe_n ? data_out : 8'bz;
module fifo_link (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [1:0] mode,      // what to do with the bytes, see below
    input  wire [7:0] data_in,
    output reg  [7:0] data_out,
    input  wire       rxf_n,     // low: the adapter has a byte for the FPGA
    input  wire       txe_n,     // low: the adapter has space for a byte
    output reg        oe_n,      // low: the adapter drives the data pins
    output reg        rd_n,
    output reg        wr_n
);
    localparam LOOPBACK = 2'd0,  // send every byte back
               PATTERN  = 2'd1,  // send 0, 1, 2, ... and 255, 0 without an end
               VECTORS  = 2'd2,  // multiply the upper by the lower four bits
               CAPTURE  = 2'd3;  // after any byte, send SAMPLES values of the signals inside
    localparam SAMPLES = 32, DEPTH = 64;
    localparam IDLE = 2'd0, TURN = 2'd1, READ = 2'd2, WRITE = 2'd3;

    reg [1:0] state;
    reg [7:0] memory [0:DEPTH-1];
    reg [5:0] first, last;
    reg [6:0] count;             // bytes in memory
    reg [7:0] pattern;
    reg [5:0] samples;           // still to record
    reg [7:0] inside;            // the signals that CAPTURE shows: a counter

    wire received = (state == READ) && !rxf_n;
    wire free     = wr_n || !txe_n;                          // data_out can take the next byte
    wire pop      = (state == WRITE) && free && (count != 0);
    wire recording = samples != 0;
    wire push     = (mode == PATTERN) ? (count < DEPTH - 1)
                  : (mode == CAPTURE) ? recording : received;
    wire [7:0] value = (mode == PATTERN) ? pattern
                     : (mode == CAPTURE) ? inside
                     : (mode == VECTORS) ? data_in[7:4] * data_in[3:0] : data_in;

    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            state <= IDLE;
            {oe_n, rd_n, wr_n} <= 3'b111;
            first <= 0; last <= 0; count <= 0;
            pattern <= 0; samples <= 0; inside <= 0; data_out <= 0;
        end else begin
            inside <= inside + 8'd1;
            if (push) begin
                memory[last] <= value;
                last <= last + 6'd1;
                if (mode == PATTERN) pattern <= pattern + 8'd1;
            end
            if (recording) samples <= samples - 6'd1;
            else if (received && mode == CAPTURE) samples <= SAMPLES;
            if (pop) begin
                data_out <= memory[first];
                first <= first + 6'd1;
            end
            count <= count + push - pop;

            case (state)
                IDLE:
                    if (count != 0 && !txe_n) state <= WRITE;
                    else if (!rxf_n && count < DEPTH - 2 && mode != PATTERN && !recording) begin
                        oe_n  <= 0;              // one clock before rd_n, so that two outputs never meet
                        state <= TURN;
                    end
                TURN: begin
                    rd_n  <= 0;
                    state <= READ;
                end
                READ:
                    if (rxf_n || count >= DEPTH - 3 || mode == CAPTURE) begin
                        {oe_n, rd_n} <= 2'b11;
                        state <= IDLE;
                    end
                WRITE:
                    if (pop) wr_n <= 0;
                    else if (free) begin
                        wr_n  <= 1;
                        state <= IDLE;
                    end
            endcase
        end
endmodule
