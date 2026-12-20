# Hearthmark

**A design studio for home artisans, made for Linux.** Draw a design once and send it to the
embroidery machine. Later versions add leather stamps and emboss plates, 3D-printed tools and
prototypes, and sand-casting patterns (design only).

Version 0.1 is the embroidery release:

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
  `.hmk` file. A `.hmk` file is a plain ZIP of JSON and PNG, readable without Hearthmark.

## Install

See [INSTALL.md](INSTALL.md) for step-by-step instructions for Raspberry Pi OS (64-bit, Debian 13
"trixie") and Ubuntu 25.04 or newer (including 26.04 LTS).

## Command line

```
hearthmark                         open the window
hearthmark stitch logo.png --size 80 --fabric velvet -o logo.dst
hearthmark check design.hmk        list problems
hearthmark samples                 copy sample designs to ~/Hearthmark/Samples
hearthmark doctor                  check the installation
```

## Before you stitch good fabric

Always stitch a test on a scrap of the same fabric first. The stitch settings are sensible
starting points, not guarantees.

## Building from source

```
python3 -m pytest tests      # needs python3-pytest
./build.sh                   # makes dist/hearthmark_<version>_all.deb
```

## License

Hearthmark is free software under the GNU General Public License version 3 or later, and comes
with **no warranty**. It bundles two MIT-licensed libraries in `third_party/`:
[pyembroidery](https://github.com/EmbroidePy/pyembroidery) (machine file formats) and
[svgelements](https://github.com/meerk40t/svgelements) (SVG reading). The stitch methods follow
widely documented machine embroidery practice, as also described by the
[Ink/Stitch](https://inkstitch.org) project.

Hearthmark is an original program. It is not affiliated with, and does not copy, any commercial
design or embroidery software.
