<div align="center">

# ms14kit

**Read, convert and generate NI Multisim 14 files with plain Python.**

Schematic symbols → SVG · `.ms14` circuits → inspect, edit, build · JSON → SPICE netlist

![Python](https://img.shields.io/badge/python-3.8%2B-3776AB?logo=python&logoColor=white)
![Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-brightgreen)
![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)
![Multisim](https://img.shields.io/badge/tested%20with-Multisim%2014.3-1f6feb)
![Status](https://img.shields.io/badge/status-experimental-orange)
![License](https://img.shields.io/badge/license-MIT-blue)

</div>

> [!IMPORTANT]
> **Unofficial project.** It is not affiliated with, endorsed by or supported by NI (National Instruments) or Emerson.
> "NI", "Multisim" and "Circuit Design Suite" are trademarks of their owners and are used here only to name the file formats this code reads.
> **This repository contains code only.** It ships no NI symbol, model, database or other NI content. See [Disclaimer](#disclaimer).

---

## Why

Multisim keeps its schematic symbols and circuits in undocumented binary formats. That makes it hard to:

- put the **real Multisim symbols** into lab reports, slides or web pages, as clean vector graphics;
- let a **script or an AI assistant** read a circuit, change component values or generate a new schematic.

ms14kit reads and writes these formats with small, dependency-free Python scripts. It works on files from **your own** Multisim installation.

## Features

| | What | Status |
|---|---|---|
| 🎨 | Export every schematic symbol of the master component database to **SVG**, with an HTML gallery and a CSV index | ✅ stable (3553/3553 symbols rendered) |
| 🧪 | Export the **instrument** symbols (multimeter, oscilloscope, function generator, …) from the instrument DLLs | ✅ stable (36 symbols) |
| 📂 | **Read** `.ms14` circuits: list components, values and the net of every pin | ✅ verified in Multisim |
| ✏️ | **Edit** component values (R, C, L, DC sources) in a `.ms14` and save it back | ✅ verified in Multisim |
| 🧩 | **Add** components and **wires** to a `.ms14` (copy a placed part, connect pins, create nets) | 🧪 experimental, verified on R, 741, XMM |
| 🤖 | **JSON → SPICE `.cir`** netlist that Multisim can open | ⚠️ works, but Multisim's own layout of imported netlists is messy |

## Supported files

| File | Where it is | Read | Write | Tool |
|---|---|:-:|:-:|---|
| `MSCOMP_S.PRD` (master component DB, Access/Jet 3) | `C:\ProgramData\National Instruments\Circuit Design Suite\14.3\database\` | ✅ | — | `dump_db.ps1` |
| Symbol BLOBs in `SYS_SYMBOL_PICTURE` (`0xAA` + PKWARE DCL) | inside the DB | ✅ | — | `msdecomp.py` |
| `BaseSymbolDocument` XML (decompressed symbol) | inside BLOBs and instrument DLLs | ✅ | — | `render.py` |
| Instrument DLLs (`INST_SYM` PE resource) | `C:\Program Files (x86)\National Instruments\Circuit Design Suite 14.3\*.dll` | ✅ | — | `extract_instruments.py` |
| `.ms14` circuit (compressed) | your projects | ✅ | — | `ms14io.py` |
| `.ms14` circuit (plain XML) | written by this tool | ✅ | ✅ | `ms14io.py`, `ms14edit.py` |
| SPICE netlist `.cir` | — | — | ✅ | `gen_cir.py` |

Only **Multisim 14.3** was tested. Other 14.x versions probably work, but older versions (`.ms13`, `.ms12`, …) were not checked.

## Quick start

```powershell
git clone https://github.com/MCarraroDev/ms14kit
cd ms14kit
python -m unittest discover tests      # self-checks, no Multisim needed
```

### 1 · Symbols → SVG

```powershell
# 1. dump the symbol BLOBs (32-bit PowerShell: Jet 4.0 OLEDB is 32-bit only)
& "$env:WINDIR\SysWOW64\WindowsPowerShell\v1.0\powershell.exe" -ExecutionPolicy Bypass -File .\dump_db.ps1 -Password '<your DB password>'

# 2. decompress + render  ->  svg\<SymbolID>_<component>.svg, svg\index.csv, svg\index.html
python build_all.py

# 3. instrument symbols   ->  svg_instruments\*.svg + index.html
python extract_instruments.py
```

> [!NOTE]
> The component database is password-protected. **This project does not include, publish or recover that password.** `dump_db.ps1` only opens the database **read-only** with a password you supply.

### 2 · Inspect and edit a circuit

```powershell
python ms14edit.py my_circuit.ms14 summary
# R3 '10kΩ' {'2': '5', '1': '1'}
# U1 '741' {'IN+': '0', 'IN-': '5', 'VS-': '-V', 'VS+': '+V', 'OUT': '6', ...}
# XMM3 '' {'2': '0', '1': '6'}

python ms14edit.py my_circuit.ms14 set my_circuit_v2.ms14 R3=22k V1=6
```

Open `my_circuit_v2.ms14` in Multisim and run the simulation as usual.

### 3 · Add parts and wires (experimental)

```powershell
python exp_dup.py  in.ms14 a.ms14 R5 R6 0 120        # copy R5 as R6, 120 units lower, unconnected
python exp_wire.py a.ms14  b.ms14 R6.1 R5.1          # wire R6 pin 1 to R5 pin 1 (joins its net)
python exp_wire.py b.ms14  c.ms14 R6.2 R7.1 400,500  # both pins free: creates a new net, with a bend
```

### 4 · JSON → SPICE netlist

```powershell
python gen_cir.py examples\rc_lowpass.json rc.cir             # works out of the box
python gen_cir.py examples\inverting_summer.json summer.cir   # needs models\741__OPAMP__1.lib
```

The JSON format is short enough for an AI assistant to write directly. It is documented at the top of [`gen_cir.py`](gen_cir.py). Sub-circuits (`U…`/`X…`) need a model file in [`models/`](models/README.md).

## How it works

<details>
<summary><b>Symbol BLOBs</b>: reversed from <code>Database.dll</code></summary>

```
byte 0      0xAA marker
bytes 1..4  checksum (little endian, not verified by this tool)
bytes 5..   PKWARE DCL "implode" stream  ->  <DrDoc Type="BaseSymbolDocument"> XML
```

The decompressor is a Python port of Mark Adler's `blast.c`. The XML attributes follow Win32 GDI conventions:

- `PS=5` is a null pen and `BS=1` a null brush;
- `PFC`/`BC` are `COLORREF` values (`0x00BBGGRR`).

`render.py` maps lines, polylines, polygons, rectangles, ellipses, circles, arcs, Béziers, text, pins and embedded bitmaps to SVG.
</details>

<details>
<summary><b>.ms14 container</b></summary>

```
36 bytes  "MSMCompressedElectronicsWorkbenchXML"
u64 LE    total uncompressed length
chunks    u32 ulen (<= 900000) · u32 clen · PKWARE DCL stream
payload   <MSMElectronicsWorkbench Schema="67"> XML
```

The container has no checksum. **Multisim 14.3 also opens the raw XML saved as `.ms14`**, so the writer saves plain XML. When you save the file again in Multisim, it is compressed again.
</details>

<details>
<summary><b>.ms14 object graph</b></summary>

The XML is a serialized MFC object graph whose objects point to each other by numeric IDs:

```
CIITSymbolComp ──CiComponent=──▶ CiComponent ──▶ CiPort ──Nodes──▶ CiNode ◀── CiCircuit
      │                                ▲                          ▲
CIITPinSymbolComp ──PortID=────────────┘                          │
      └─ CIITPinConnectorComp ─▶ CODPinComp ◀─Connect1/2─ CIITLinkComp (wire) ──Node=─┘
```

A component value is stored in four places:

- `CiaParamList` (string and number);
- two `Attributes` entries;
- the schematic label.

`ms14edit.py` updates all four. `exp_dup.py` and `exp_wire.py` copy and renumber these objects so that the graph stays consistent.
</details>

## Verified in Multisim 14.3

Each test file was opened in Multisim, simulated, and the meter reading was compared with a hand calculation:

| Test | Change | Expected | Multisim |
|---|---|---:|---:|
| A | plain-XML `.ms14` round-trip | −7.078 V | −7.078 V ✅ |
| B | R3 10k → 22k | −4.33 V | −4.329 V ✅ |
| C | V1 12 → 6 V, R5 → 22k | −7.79 V | −7.784 V ✅ |
| D2 | new R6 wired in parallel to R5 | −3.54 V | −3.538 V ✅ |
| D3 | R6+R7 in series through a new net | −4.72 V | −4.718 V ✅ |
| D4 | new 741 follower + new multimeter | −4.72 V | −4.717 V ✅ |

## Tools

| Script | Role |
|---|---|
| [`dump_db.ps1`](dump_db.ps1) | read-only dump of symbol BLOBs and component↔symbol mapping (32-bit PowerShell) |
| [`msdecomp.py`](msdecomp.py) | PKWARE DCL decompressor (`explode`) and BLOB unwrapper |
| [`render.py`](render.py) | `BaseSymbolDocument` XML → SVG |
| [`build_all.py`](build_all.py) | batch: dump → `svg/` + `index.csv` + `index.html` |
| [`extract_instruments.py`](extract_instruments.py) | instrument symbols from DLL resources → `svg_instruments/` |
| [`ms14io.py`](ms14io.py) | read/write `.ms14` |
| [`ms14edit.py`](ms14edit.py) | circuit summary, set component values |
| [`exp_dup.py`](exp_dup.py) | 🧪 copy a placed component |
| [`exp_wire.py`](exp_wire.py) | 🧪 wire two pins, create nets |
| [`gen_cir.py`](gen_cir.py) | JSON → SPICE `.cir` |

## Requirements

- **Python 3.8+** (developed on 3.15). Only the standard library is needed.
- **Optional:** [Pillow](https://pypi.org/project/Pillow/), which `render.py` uses to turn embedded BMP bitmaps into smaller PNGs. Without it, bitmaps stay BMP.
- **For `dump_db.ps1`:** Windows with 32-bit PowerShell and the **Microsoft Jet 4.0 OLE DB** provider, which Windows ships in 32-bit form only.
- **A licensed Multisim 14.3 installation** as the source of symbols and circuits.

## Limitations and roadmap

- [ ] `ms14build.py`: build a whole schematic from JSON (place, rotate and wire parts, then remove the template's own parts)
- [ ] Copy the ±V rail symbols (`CVirtualConnector`): their stored pin coordinates do not match the drawing yet, so for now op-amps are powered with wires to the sources
- [ ] Rotation and mirroring of copied parts
- [ ] Compressed `.ms14` writer: needs a real DCL `implode` (Multisim rejected a literal-only stream)
- [ ] Older formats (`.ms13` and earlier)

## Disclaimer

- This is an **independent interoperability project**. Its purpose is to let you use files you created, or data from software you are licensed to use, in other tools.
- **No NI content is distributed here.** The repository holds no symbols, SPICE models, databases, DLLs or circuit files from NI. Everything the scripts produce comes from **your own installation**. Keep that output for your own use and check your Multisim license before you share it.
- The database password is **not** included, published or recovered by this code.
- The formats were documented by observing files and through reverse engineering for interoperability (cf. EU Directive 2009/24/EC, art. 6). The project may break with any Multisim update.
- The software is provided **as is**, without warranty of any kind. **Back up your circuits** before you edit them with these tools.

## License

[MIT](LICENSE) © 2026 MCarraroDev.
`msdecomp.py` contains a port of Mark Adler's `blast.c` (zlib license, see [NOTICE](NOTICE); original notice kept in the file).
