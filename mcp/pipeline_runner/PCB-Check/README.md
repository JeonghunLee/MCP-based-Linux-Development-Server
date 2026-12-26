# PCB-Check

Checks a circuit board in the order in which it is made: circuit diagram, layout, simulation, files for the factory.
A mistake in the diagram ends the run, because the later steps would only repeat it. **It orders nothing.**

It needs KiCad, ngspice, and Gerbv.

```bash
lnxdev-pipeline run PCB-Check
```
