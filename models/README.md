# models/

`gen_cir.py` copies `.SUBCKT` definitions from `models/<name>.lib` into the netlist.

No model ships with this repository: SPICE models bundled with Multisim belong to NI.
Put here a model you are allowed to use, for example one exported from your own
Multisim install or a vendor model such as a manufacturer's op-amp macromodel.

The first line of the file must be `.SUBCKT <name> ...` and `<name>` must match the file name.
