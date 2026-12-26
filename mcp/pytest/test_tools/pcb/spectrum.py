"""Runs in GNU Radio: gnuradio-python spectrum.py <samples> <spectrum>. Both files have 32-bit numbers.

It returns the size of each frequency from 0 to half of the sample rate. The samples must hold whole periods.
"""

import sys
from pathlib import Path

from gnuradio import blocks, fft, gr

source, target = sys.argv[1:]
count = Path(source).stat().st_size // 4
flow = gr.top_block()
parts = [
    blocks.file_source(gr.sizeof_float, source, False),
    blocks.float_to_complex(),
    blocks.stream_to_vector(gr.sizeof_gr_complex, count),
    fft.fft_vcc(count, True, [], False),
    blocks.complex_to_mag(count),
    blocks.vector_to_stream(gr.sizeof_float, count),
    blocks.multiply_const_ff(2 / count),
    blocks.head(gr.sizeof_float, count // 2),
    blocks.file_sink(gr.sizeof_float, target),
]
flow.connect(*parts)
flow.run()
