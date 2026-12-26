// Makes the simulator save every signal of the logic, for the checks in Python and for GTKWave.
module waves;
    initial begin
        $dumpfile("waves.vcd");
        $dumpvars(0, `LOGIC);
    end
endmodule
