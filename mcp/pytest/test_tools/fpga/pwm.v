// A signal that is high for "duty" of PERIOD clocks.
module pwm #(parameter PERIOD = 100) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] duty,
    output reg        out
);
    reg [7:0] count;

    always @(posedge clk or negedge rst_n)
        if (!rst_n) begin
            count <= 0;
            out   <= 0;
        end else begin
            count <= (count == PERIOD - 1) ? 8'd0 : count + 8'd1;
            out   <= count < duty;
        end
endmodule
