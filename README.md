# Fdesigner Studio

**Fashion designer engineering studio suite, made for Linux.** The free home owner's version of an
international fashion designer's studio: from materials and measurements to sewing patterns on the
plotter, garments that move on an animated body, machine embroidery, leather stamps and plates, and
3D-printed tools.

Fdesigner Studio was called **Hearthmark** before version 0.14. The command is now `fdesigner`
(`hearthmark` still works), and Hearthmark files (`.hmk` designs, `.hmp` patterns) and the
`~/Hearthmark` folder keep working. New installs keep their work in `~/Fdesigner`.

Version 0.21 adds **studio records, a digital library and scan privacy**:

* **Scan privacy**: a body scan is only read to measure it. The profile keeps the measurements and
  that a scan was used, never the scan's file name; garments are shown on a plain mannequin made from
  the measurements. *Save the base model* exports that faceless mannequin (OBJ for 3D programs, STL to
  print a dress form). Scans are never copied unless you turn on *Keep a private copy of body scans*
  under Add-ons (then they go in Measurements/Scans, readable only by you).
* **Records** (toolbar): materials with what is left and a warning level, purchases with supplier,
  price and the receipt, and what you used. Tech packs say whether your stock has enough fabric.
  `fdesigner records` lists what is running low and this year's spending.
* **Library**: patterns, designs, 3D models, textures, pictures, fonts and stitch files in one
  searchable list, each with its source and licence; *Check licences* flags "personal use only".
  Scans of people are refused. `fdesigner library add|search|check`.
* Everything is one SQLite file (~/Fdesigner/Studio records.sqlite, readable only by you, no server,
  no password). *Save as Excel* and *Read from Excel* go through it, so there is one main copy;
  reading a sheet adds and updates rows and never deletes.

Version 0.20 adds **AIpparel** and **body scanner reports**:

* **Ask AIpparel...** (experimental, the PC with the NVIDIA card): AIpparel (Stanford, CVPR 2025,
  MIT licence) is an AI taught on 120,000 sewing patterns. Describe a garment, name an occasion, show
  it a photo or sketch, or ask it to change one of your patterns, and it answers with a GarmentCode
  pattern that opens as a normal Fdesigner pattern. `fdesigner aipparel setup` adds it (asks first;
  about 55 GB of downloads, 37 GB kept; its own Python 3.11 and PyTorch for CUDA 12.8 so RTX 50-series
  cards work; the language model runs in 4-bit to fit 8 GB). Then
  `fdesigner aipparel "a wrap dress with flutter sleeves"`. Not yet run on a real RTX 5060.
* **Body scanner measurements** now come in from Excel (.xlsx) and PDF reports as well as CSV and
  JSON, with Chinese labels (胸围, 腰围, 臀围, 身高 ...) as used by HOWBODY and other scanners.
  Body composition, weight and posture numbers are left out; only tape measurements are used. On a
  pattern: *Measurements > From a scan or scanner export*, and choose the report.

Version 0.19 adds **camera assist, licence checks and plugins**:

* **Camera**: take a photo with a webcam (or open one from your phone), click both ends of something
  you know the size of (a ruler, a bank card, A4 or Letter paper, the hoop) and the photo becomes a
  guide at true size, so a design lands exactly on a pocket, collar or hooped piece. Or click the
  fabric to read its colour and nearest thread, and use it on the selected shapes.
* **Can I sell this?** checks a design or a whole project: the licence inside each font used for
  text, where material pictures came from, pictures, drawings and stitch files brought in, and words
  that look like brand or character names. A reminder, not legal advice. `fdesigner licences`.
* **Plugins**: folders of Python in ~/Fdesigner/Plugins that add tools, exports and templates. Each
  one stays off until you turn it on (it runs with your permissions), its licence is shown, and a
  broken one is skipped. *Add the example plugin* installs "Border repeat". `fdesigner plugins`.

Version 0.18 adds **laser engraving, CNC carving and molds**:

* **Laser engrave or cut (G-code)** for GRBL diode and CO2 lasers (LaserGRBL, LightBurn, xTool,
  Sculpfun, Ortur, Atomstack). Areas are filled back and forth, lines are traced, and cut mode cuts
  holes before outlines. Starting settings for leather, plywood, wood, felt, cotton, card, cork and
  acrylic; always test on scrap. Never laser PVC, vinyl or faux leather. `fdesigner laser`.
* **CNC carving (G-code)** carves a stamp, plate or relief tile in wood, MDF, wax or HDPE on a GRBL
  router: a flat end mill roughs it in layers, then a ball nose finishes it. The bit's shape is
  allowed for, so it never cuts below the design. It pauses before each bit change. `fdesigner carve`.
* **Molds**: *Mold to cast it* makes an open mold of a relief for silicone, resin, plaster, soap or
  wax and says how many ml to mix. *Two-part mold* turns any STL, 3MF, OBJ or scan into two halves
  with alignment keys and a pour hole (Studio engines). `fdesigner mold`.

Version 0.17 adds four everyday studio tools:

* **Versions**: every save is kept inside the design. *Versions* shows an earlier save beside the
  current one with what changed (shapes added, removed or recoloured, size, stitches, minutes), and
  *Bring this version back* restores it. Undo takes it away again.
* **Templates**: *From a template...* on a project starts an A-line or full circle skirt, a fitted
  top or sleeveless shell, wide trousers, weighted velvet drapes, a monogram, an appliqué napkin
  heart, a drape tie-back flower, a leather coaster or a belt panel, ready to change.
* **Backups**: `fdesigner backup` saves a dated copy of your work (not the downloadable material
  packs) into ~/Fdesigner Backups and keeps the newest 14. `fdesigner backup --on` does it every
  night at 02:30, with no password. `--to` picks a USB stick; `--restore` unpacks a backup into a new
  folder beside your work, never over it. Also under Add-ons.
* **Portfolio PDF** on a project: a cover with your notes and mood board, a page per design and a
  page per pattern with the garment on the body.

Version 0.16 adds four roadmap items:

* **Appliqué**: set an area's stitch to *Appliqué*. It sews a placement line, stops so you can lay
  the patch fabric, sews the tack-down, stops so you can trim, then covers the raw edge with a 3 mm
  satin. The stops are real machine stops in the file, and the thread sheet lists them.
* **Cutter and laser files**: *Cutter or laser file* saves the design's outlines at true size as SVG
  (laser and craft cutters), DXF (CAD and laser) or HP-GL .plt (vinyl and pattern cutters; send it
  through My machines like a plotter). Choose appliqué patches only to cut the fabric before stitching.
  Command: `fdesigner cutfile design.hmk -o patch.svg --applique`.
* **My threads**: the spools at home with metres left. Each design shows what every needle needs,
  matched to your nearest spool, with a warning when one is short or missing; *I sewed it* takes the
  thread off. Command: `fdesigner threads design.hmk`.
* **Cost estimates** from your own prices (thread, stabilizer, zips, fabric per metre) on the thread
  sheet and in the tech pack's bill of materials.

Version 0.15 adds **colorways and tech packs**. Give a pattern several colorways (main fabric,
lining, contrast, thread); the one shown colours See it move. **Tech pack PDF** makes the document a
sewist or small workroom needs: a cover with the cut pieces in the colorway, a still of the garment
on the body and every colorway's swatches; a spec sheet of finished measurements for every size with
tolerances; a bill of materials (fabric per size with its weight, lining, thread, hem chain, zip,
interfacing); and the cut list with construction notes.

Version 0.14 adds **GarmentCode patterns** in and out. Open a GarmentCode `*_specification.json`
(the MIT-licensed format used by GarmentCodeData, AIpparel and ChatGarment) and its panels become a
pattern that prints full size, tiles, plots and lays out like any other, with notches where seams
are stitched. Every pattern's files now include a GarmentCode specification too.

Version 0.13 runs **See it move on the graphics card** with NVIDIA Warp (Apache-2.0), with the same
results as before and a Studio detail setting four times finer, and **tops and trousers** now move.

Version 0.10 adds **See it move**: the drafted garment on an animated body (a mannequin with a
skeleton, sized from the person's measurements or a standard size) that stands, walks, turns,
twirls or sways; drapes hang from a rod in still air, a breeze or a gust from an open window.

* **Fabric weight**: presets from silk chiffon (30 g/m²) to drapery velvet (450 g/m²), or type your own.
* **Hem weights**: a hem chain in grams per metre, or small weights in grams each at a chosen spacing,
  much lighter than drapery weights if you like, to compare the effect of every gram.
* **Embroidery on the fabric**: pick a design from the project; Fdesigner Studio works out its stitches,
  thread weight and the stabilizer left in, then makes that area heavier, stiffer and slightly drawn in.
* **Side by side**: two versions at once with the garment's weight, hem flare and flutter.
* **Save** a video (MP4 with ffmpeg, else GIF) or the moment as an OBJ 3D model for Blender.

The cloth is a position-based mass-spring simulation in numpy (no graphics card needed), with air
drag across the fabric's surface. It shows tendencies (a heavier hem flares later and swings with
more momentum, light fabric flutters), not laboratory-exact drape. Skirts, drapes, tops (with
sleeves that follow the arms) and trousers all move. With the Studio engines, NVIDIA Warp runs it
on the graphics card, with a Studio detail setting four times finer.

Version 0.9 went **from measurements to the pattern on the plotter**. *Sew clothing or drapes* drafts
pattern pieces (fitted top with sleeves, skirt, trousers, drapes with lining and tie-backs) with seam
allowance, grain lines, notches, darts and cutting instructions.

* **Standard sizes**, graded: Women US 6 to 20 and Men chest 36 to 48 (Fdesigner Studio's own size charts),
  shown nested in one colour per size.
* **Made to measure**: a measurement profile for each person, in inches or cm, with how-to-measure help.
  Profiles are kept only on this computer (`~/Fdesigner/Measurements`, readable only by you).
* **Auto-measure from a 3D body scan**: open the scan itself (OBJ, PLY or STL, standing in an A-pose)
  and Fdesigner Studio measures bust, waist, hip, neck, upper arm and knee girths, height, rise and the
  lengths between them; or open the measurement export (CSV or JSON) of a body scanner or scanning
  app (Fit3D, Styku, ShapeScale, TrueToForm and others: names are matched to Fdesigner Studio's
  measurements). Anything a scan cannot give is filled from the nearest size and marked to check.
* **True-scale outputs**: full-size PDF for wide-format printers, plotters and print shops; home-printer
  PDF tiled on Letter, A4, Legal, A3 or Tabloid with 10 cm and 4 inch test squares and a page map;
  HP-GL (.plt) for pen plotters and cutters; SVG; DXF in the AAMA style for other pattern software;
  a cutting layout with how much fabric (and lining) to buy.
* **Plotters in My machines**: a printer queue on this computer (HP DesignJet, Canon imagePROGRAF,
  Epson SureColor... always at 100 %), HP-GL over the network (port 9100), a USB or serial cable, a USB
  stick or a hot folder.

The pattern blocks are starting points: sew a test garment before cutting good fabric. The scan
measuring was tested on a synthetic body, not yet on a real scan; plotters were tested against
stand-ins, not real machines.

Version 0.8 started the **fashion studio**: every project has a **Mood board** for the collection.
Pin pictures (or drag them in), color swatches, material swatches, notes and the project's own
designs, arrange them, and save the board as a PNG or PDF to print or share.
The Studio view **Assistant** can now use a local AI model through Ollama (for example the
`qwen3.5:4b` or `llama3.2:3b` models Tax Suite installs on the Pi). The model only picks from
Fdesigner Studio's own list of safe steps; Fdesigner Studio writes each step out, you read them and press
*Do it*, and every step can be undone. Without Ollama it uses its built-in rules, fully offline.

Version 0.7 added **Send to my machine**. Set machines up once in *My machines*, then send with one
button (also from the assistant: "send it to my printer", and from a project's newest outputs).

| Machine | Ways to connect |
| --- | --- |
| Embroidery machines (any that read DST, PES, JEF, EXP, VP3, XXX or U01) | USB stick or card; the machine itself over its USB cable when it shows up as a drive; a shared network folder (networked multi-needle machines); FTP |
| 3D printers | OctoPrint; Klipper through Moonraker (Voron, Creality K1/K2, Sovol, Elegoo Neptune 4, Qidi...); PrusaLink (MK4, MK3.9, XL, MINI, Core One); Duet / RepRapFirmware; Bambu Lab LAN mode (upload of a sliced .gcode.3mf); USB cable to Marlin printers (Creality Ender, Prusa MK3, Anycubic, Artillery...); SD card; or open in your slicer |

Models are sliced first with PrusaSlicer's command line and your own printer profile
(`sudo apt install prusa-slicer`). A print never starts unless you tick *Start printing* and
confirm. API keys are stored only in `~/.config/fdesigner/machines.json` (or `~/.config/hearthmark/` from before 0.14), readable only by you.
These connections were tested against stand-in servers, not real machines yet.

Version 0.6 added **Studio view**, switched on from the toolbar (Simple view stays the default).
It has a dark theme and docked panels you can move, close and bring back: a **Parts** palette (tools
and ready-made shapes: circle, ring and square frames, scalloped medallion, star, heart, leaf, wave
and satin bar), **Layers**, **Properties** (X, Y, width and height in mm, turn and scale sliders,
an align-to-the-hoop pad, switches), a **Design / Blueprint / Split** canvas with a measured
blueprint, **Try it on** (the design on velvet, linen, denim or felt, on pressed leather, or on a
220 mm printer bed, with a light-direction slider), and an offline **Assistant**: type "add a star
30 mm, then fill it with burgundy velvet", read the steps, press *Do it*. Every step can be undone.


Version 0.5 added **projects**, the first part of the design engineering studio. A project keeps one
job together in `~/Fdesigner/Projects/<name>` (designs, pictures, outputs). **Make everything**
builds every design for its craft in one press: stitch files, thread sheets and stitch pictures for
embroidery; STL, 3MF and a preview for stamps and plates; SVG and PNG for drawings. Each run goes
into a dated folder with a `report.txt`. One **Problems** list covers the whole project.

Version 0.4 added **leather stamps and emboss plates**. Pick *Emboss or tool leather* on the start
screen, draw or bring in a design, and Fdesigner Studio turns it into a 3D tool: a mirrored **stamp** that
presses the design into leather, a mirrored **emboss plate** that makes it rise, or an unmirrored
**relief** for tiles, prototypes and casting patterns. Edges get a smooth slope, every shape
boundary becomes a clean carved line, and seed patterns and materials become surface texture. A
light-and-shadow preview shows the printed tool next to the pressed leather. Export STL (any 3D
printer), 3MF (PrusaSlicer, Cura, Bambu Studio) or OBJ (Blender), or a 16-bit height map for CNC
and other software. From the command line: `fdesigner relief design.svg --kind stamp -o stamp.stl`.

Version 0.3 added pictures, patterns and materials:

- **Pictures up to 8K.** Bring in photos and scans up to 7680 px. Place one under the design as a
  see-through **picture to trace over**, move and resize it, and **extract a design** from it at any
  time: color areas, or stitch lines from a line drawing.
- **Save pictures at HD, 4K or 8K**, of the artwork or of the stitches.
- **Seed patterns.** Grow a repeating pattern from a seed, pick the child you like and keep
  breeding. Keep favorites in pattern books, share them as short codes, save them as pictures or
  16-bit height maps, and turn them into stitch areas.
- **Materials library.** 24 realistic surfaces drawn by Fdesigner Studio that work offline (leathers,
  suede, velvets, linen, denim, felt, hammered brass and copper, brushed pewter, cast bronze, oak,
  walnut, cork, 3D-print layers, casting sand), shown with light and shadow. Online, browse the
  free CC0 libraries [ambientCG](https://ambientcg.com) and [Poly Haven](https://polyhaven.com)
  and download materials from 1K to 8K into *My materials* (`~/Fdesigner/Materials`). Fill shapes
  with a material, turn it into stitch areas, trace over it, or save its height map for leather
  and 3D work. The source and license of each downloaded material are kept with it.

Version 0.1 was the embroidery release:

- **Start from what you want to make.** The start screen has big cards: *Embroider it*,
  *Just draw*, and *Open a design*. Leather, 3D printing and casting cards are there, marked
  "Coming in a later version".
- **Artwork from anywhere.** Bring in SVG drawings (from Inkscape, Illustrator, CorelDRAW,
  Affinity, Canva), pictures (PNG, JPEG and more, traced to 8 colors or fewer), typed text and
  monograms, or draw rectangles, ovals, pen shapes and lines.
- **Stitches made for you.** Fill (tatami), satin and running stitches, with underlay, pull
  compensation, tie-in and tie-off stitches, trims between distant pieces, and knockouts so
  hidden layers aren't sewn twice.
- **Fabric presets.** Velvet (including second-chance drapery velvet), satin and silk, wool
  suiting, cotton and linen, denim and canvas, leather and faux leather. Each sets stitch spacing
  and underlay and gives plain advice (topping, stabilizer, needle size).
- **8-needle board.** Colors are mapped to needles 1 to 8. Too many colors? One button merges
  the closest ones.
- **Check list in plain words**, each with a Fix button where one is possible: outside the hoop,
  too many colors, too dense for the fabric, very short stitches, long sews.
- **Play stitching** to watch the design sew in order.
- **Export for my machine:** Tajima DST (most multi-needle machines), Brother/Baby Lock PES,
  Janome JEF, Melco/Bernina EXP, Husqvarna Viking/Pfaff VP3, Singer XXX, Barudan U01. USB sticks
  are offered first. A one-page **thread sheet PDF** lists needles, colors, sewing order and
  fabric tips.
- **Opens stitch files** from other software (DST, PES, JEF, EXP, VP3, HUS and about 40 more) to
  view, play and convert for another machine.
- **Never lose work.** Unlimited undo, and every save keeps the previous 20 versions inside the
  `.hmk` file. A `.hmk` file is a plain ZIP of JSON and PNG, readable without Fdesigner Studio.

## Editions, add-ons and the local AI

Fdesigner Studio comes in three editions, picked at `fdesigner setup` (suggested from the size of the
card, and Studio when an NVIDIA graphics card with 8 GB or more is found). Setup shows every addition and its size, asks, and only then installs.

- **Light** (64 GB card): FFmpeg, printer queues and serial cable support, plus the small AI
  model `lfm3:1.7b`.
- **Full** (128 GB card): Light, plus Inkscape, PrusaSlicer, Blender and GIMP for the files
  Fdesigner Studio makes, 40 offline CC0 materials, and the `qwen3.5:4b` assistant model.
- **Studio** (a PC with Ubuntu 25.04 or newer and an NVIDIA card, 8 GB or more): the power-user
  atelier, about 29 GB. Everything in Full, plus the `qwen3.5:9b` assistant (Apache-2.0) on the
  graphics card, 100 fabrics and 50 leathers at 4K and 100 metals and woods at 2K (CC0 from
  ambientCG, each keeps its license in `info.json`), Krita (GPL-3.0), MeshLab (GPL-3.0),
  OpenSCAD (GPL-2.0), and engines from existing libraries: trimesh (MIT) and manifold3d
  (Apache-2.0), which open GLB, glTF, 3MF, OFF and DAE body scans. `--with fabrics-8k` adds the
  40 most-used fabrics at 8K, about 44 GB in all. Setup checks free space first, and a download
  that stops can be started again.

The PC can lend its AI to the Pi: run `fdesigner share-ai` on the PC (it asks first, and
`--stop` undoes it), then `fdesigner use-ai <PC address>` on the Pi, or type the address under
**Add-ons and AI**. Ollama has no password, so only share it on your own home network.

Both models are the ones Tax Suite already uses, so on a Pi that runs both programs the model is
downloaded once and loaded by one Ollama inside Tax Suite's memory cap.

Space used after setup, about (GB):

| Edition | Tax Suite | Fdesigner Studio apps | Fdesigner Studio with AI | Both on one Pi |
|---|---|---|---|---|
| Light | 15.0 | 0.3 | 2.0 | 15.3 |
| Full | 22.0 | 1.8 | 5.8 | 23.8 |

Fdesigner Studio itself is a 0.24 MB package (1.7 MB installed) and uses about 120 MB of memory.
Add-on sizes come from Ubuntu 24.04 package data and are estimates. `fdesigner sizes` prints the
table; `fdesigner doctor` and the **Add-ons and AI** button show what is installed.

### The sewing assistant

On a sewing pattern, **Ask the sewing assistant** answers fitting and fabric questions from 20
built-in sewing notes (ease, grain, nap, velvet, hem weights, stabilizers, full bust adjustment,
sway back, toiles and more), and turns requests such as *"A-line, 12 cm flare in chiffon, 15 g/m
hem chain, show me a twirl"* into a checklist of steps. Nothing changes until you press **Do it**.
With Ollama running, the local model writes the answer; it can only choose from Fdesigner Studio's own
list of steps, and every value is checked and limited.

**About fashion-trained AI models.** As of December 2026 the published models trained for sewing
patterns are research models that need a PC with an NVIDIA graphics card, not a Raspberry Pi:
[AIpparel](https://huggingface.co/georgeNakayama/AIpparel) (CVPR 2025, MIT license, 7 billion
parameters, makes and edits sewing patterns from text and pictures) and
[ChatGarment](https://github.com/biansy000/chatgarment) (CVPR 2025, Apache-2.0 code, weights
license not stated). Both write [GarmentCode](https://pypi.org/project/pygarment/) patterns (MIT).
Fdesigner Studio uses a general local model plus its own sewing notes instead. AIpparel is about 14 GB at
full precision, more than an 8 GB card holds, so it would need compressing; it is planned as an
optional, experimental Studio add-on (about 20 GB more) once it has been tried on a real PC.

## Install

See [INSTALL.md](INSTALL.md) for step-by-step instructions for Raspberry Pi OS (64-bit, Debian 13
"trixie") and Ubuntu 25.04 or newer (including 26.04 LTS).

## Command line

```
fdesigner                          open the window
fdesigner stitch logo.png --size 80 --fabric velvet -o logo.dst
fdesigner check design.hmk        list problems
fdesigner samples                 copy sample designs to ~/Fdesigner/Samples
fdesigner doctor                  check the installation, add-ons and AI
fdesigner setup                   add the free programs and AI for your edition (asks first)
fdesigner sizes                   space used by Fdesigner Studio and Tax Suite, alone and together
fdesigner setup --edition studio  the PC atelier (add --with fabrics-8k for 8K fabrics)
fdesigner share-ai                on the PC: let the Pi use its AI (asks first; --stop undoes)
fdesigner use-ai 192.168.1.20     on the Pi: use the PC's AI (local = this computer again)
fdesigner laser design.hmk -o x.gcode --mode both --material leather
fdesigner carve stamp.hmk -o x.nc  CNC router G-code (roughing + ball-nose finish)
fdesigner mold stamp.hmk -o x.stl  open mold; or an .stl source for a two-part mold
fdesigner licences MyProject/      can I sell this? (fonts, materials, pictures, brands)
fdesigner plugins --example       add the example plugin; --on NAME / --off NAME
fdesigner aipparel setup          add the AI pattern maker (PC with an NVIDIA card; asks first)
fdesigner aipparel "a wrap dress" an AI-made pattern into ~/Fdesigner/AI patterns (--image, --change)
fdesigner records --export r.xlsx  studio records as Excel (--read r.xlsx --table materials)
fdesigner library search lace     the digital library (add FILE --license CC0, check)
fdesigner base-model Jane -o j.obj  faceless mannequin from a measurement profile
fdesigner backup                  back up your work now (--on nightly, --list, --restore FILE)
```

## Before you stitch good fabric

Always stitch a test on a scrap of the same fabric first. The stitch settings are sensible
starting points, not guarantees.

## Building from source

```
python3 -m pytest tests      # needs python3-pytest
./build.sh                   # makes dist/fdesigner-studio_<version>_all.deb
```

## License

Fdesigner Studio is free software under the GNU General Public License version 3 or later, and comes
with **no warranty**. It bundles two MIT-licensed libraries in `third_party/`:
[pyembroidery](https://github.com/EmbroidePy/pyembroidery) (machine file formats) and
[svgelements](https://github.com/meerk40t/svgelements) (SVG reading). The stitch methods follow
widely documented machine embroidery practice, as also described by the
[Ink/Stitch](https://inkstitch.org) project.

Fdesigner Studio is an original program. It is not affiliated with, and does not copy, any commercial
design or embroidery software.
