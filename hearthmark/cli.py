"""Command line. `hearthmark` alone opens the window; the sub-commands help with scripts and fixing problems."""
import argparse
import os
import platform
import shutil
import sys

from . import __version__


def _design_from(path, hoop, fabric, size_mm):
    from . import importers
    from .model import Design
    if path.lower().endswith(".hmk"):
        d = Design.load(path)
        if hoop:
            d.hoop = hoop
        if fabric:
            d.fabric = fabric
        return d
    d = Design(name=os.path.splitext(os.path.basename(path))[0], hoop=hoop or "5x7", fabric=fabric or "cotton")
    d.shapes = importers.load_any(path, width_mm=size_mm or 90.0) if path.lower().endswith(importers.IMAGE_TYPES) \
        else importers.load_any(path)
    if not d.shapes:
        raise SystemExit("Nothing to stitch was found in %s." % path)
    if size_mm:
        d.scale_to(size_mm)
    else:
        d.fit_to_hoop(0.8)
    if len(d.colors_used()) > 8:
        d.merge_to_needles()
    return d


def cmd_stitch(a):
    from . import stitches, export, checks
    d = _design_from(a.input, a.hoop, a.fabric, a.size)
    plan = stitches.plan(d)
    for p in checks.check(d, plan):
        print("[%s] %s" % (p.level, p.message))
    out = a.output or os.path.splitext(a.input)[0] + ".dst"
    export.write_machine_file(plan, d, out)
    print("Wrote %s: %s stitches, %d color changes, %d trims." % (out, "{:,}".format(plan.stitch_count()),
                                                                 plan.color_changes(), plan.trims()))
    if not a.no_sheet:
        sheet = os.path.splitext(out)[0] + "-thread-sheet.pdf"
        export.thread_sheet_pdf(plan, d, sheet)
        print("Wrote %s" % sheet)
    if a.save:
        d.save(a.save)
        print("Saved design %s" % a.save)
    return 0


def cmd_check(a):
    from . import stitches, checks
    d = _design_from(a.input, a.hoop, a.fabric, None)
    plan = stitches.plan(d)
    problems = checks.check(d, plan)
    for p in problems:
        print("[%s] %s" % (p.level, p.message))
    print("%s stitches, about %d minutes." % ("{:,}".format(plan.stitch_count()), round(plan.minutes())))
    return 1 if any(p.level == "stop" for p in problems) else 0


def cmd_relief(a):
    from . import relief
    d = _design_from(a.input, None, None, a.size)
    r = dict(relief.settings(d))
    for k in ("kind", "depth", "bevel", "base", "texture"):
        v = getattr(a, k)
        if v is not None:
            r[k] = v
    d.relief = r
    out = a.output or os.path.splitext(a.input)[0] + ".stl"
    print("Wrote %s: %s" % (out, relief.export(d, out, step_mm=a.step)))
    return 0


def cmd_samples(a):
    from . import paths
    dest = os.path.expanduser(a.folder) if a.folder else paths.sub("Samples")
    os.makedirs(dest, exist_ok=True)
    src = _data_dir("samples")
    n = 0
    for f in sorted(os.listdir(src)):
        target = os.path.join(dest, f)
        if not os.path.exists(target):
            shutil.copy(os.path.join(src, f), target)
            n += 1
    print("Copied %d sample designs to %s" % (n, dest))
    return 0


def cmd_doctor(a):
    ok = True

    def line(good, label, detail=""):
        nonlocal ok
        ok = ok and good
        print("%-4s %s%s" % ("OK" if good else "FIX", label, ("  (" + detail + ")") if detail else ""))

    line(True, "Fdesigner Studio %s" % __version__, "Python %s on %s" % (platform.python_version(), platform.machine()))
    for mod, pkg in (("shapely", "python3-shapely"), ("PIL", "python3-pil"), ("reportlab", "python3-reportlab"),
                     ("numpy", "python3-numpy"), ("PySide6.QtWidgets", "python3-pyside6.qtwidgets"),
                     ("pyembroidery", "bundled"), ("svgelements", "bundled")):
        try:
            __import__(mod)
            line(True, mod)
        except Exception as e:  # noqa: BLE001
            line(False, mod, "install %s: %s" % (pkg, e))
    from . import paths
    for p in (paths.home(), paths.sub("Designs"), paths.sub("Exports")):
        folder = p.replace(os.path.expanduser("~"), "~", 1)
        line(os.path.isdir(p) or not os.path.exists(p), folder, "will be created on first start" if not os.path.exists(p) else "")
    from . import export, stack
    usb = export.usb_folders()
    line(True, "USB sticks seen", ", ".join(usb) if usb else "none plugged in")
    for good, label, detail in stack.doctor_lines():
        if good and "missing" in detail:
            print("%-4s %s  (%s)" % ("--", label, detail))     # optional, not chosen
        else:
            line(good, label, detail)
    print("All good." if ok else "Some items need fixing (see FIX lines).")
    return 0 if ok else 1


def cmd_setup(a):
    from . import stack
    ed = a.edition
    if not ed:
        sug = stack.suggested_edition()
        g = stack.gpu_info()
        print("This computer has %.0f GB of storage%s. Which edition?" % (
            stack.card_gb(), (" and a %s (%.1f GB)" % (g[0], g[1] / 1024)) if g else ""))
        for i, (k, e) in enumerate(stack.EDITIONS.items(), 1):
            print("  %d. %s%s" % (i, e["label"], "  (suggested)" if k == sug else ""))
        pick = input("Type 1, 2 or 3 (Enter = suggested): ").strip()
        ed = {"1": "light", "2": "full", "3": "studio"}.get(pick, sug)
    return stack.setup(ed, a.yes, extras=tuple(a.with_ or ()))


def cmd_cutfile(a):
    from . import cutfile
    from .model import Design
    d = Design.load(a.design)
    path, n = cutfile.write(d, a.output, "applique" if a.applique else "areas", a.tool)
    print("Saved %s: %d cut lines at true size." % (path, n))
    return 0


def cmd_laser(a):
    from . import engrave
    from .model import Design
    info = engrave.write(Design.load(a.design), a.output, mode=a.mode, mat=a.material)
    print("Saved %s: %.0f x %.0f mm on %s, about %d minutes. Frame it and test on scrap first."
          % (a.output, info["width"], info["height"], info["material"], max(1, round(info["minutes"]))))
    print(engrave.NEVER)
    return 0


def cmd_carve(a):
    from . import cnc
    from .model import Design
    info = cnc.write(Design.load(a.design), a.output, rough=a.rough, finish=a.finish)
    print("Saved %s: stock %.0f x %.0f mm, %.1f mm deep, about %d minutes."
          % (a.output, info["width"], info["height"], info["depth"], max(1, round(info["minutes"]))))
    return 0


def cmd_mold(a):
    from . import molds
    if a.source.lower().endswith(".hmk"):
        from .model import Design
        info = molds.box_mold(Design.load(a.source), a.output)
        print("Saved %s: %.0f x %.0f mm. Mix about %.0f ml." % (a.output, info["width"], info["depth"], info["ml"]))
    else:
        for p in molds.two_part(a.source, os.path.splitext(a.output)[0]):
            print("Saved %s" % p)
    return 0


def cmd_licences(a):
    from . import licensing
    if os.path.isdir(a.target):
        rows = licensing.check_project(a.target)
    else:
        from .model import Design
        rows = licensing.check(Design.load(a.target))
    for lvl, line in rows:
        print({"ok": "OK   ", "check": "CHECK", "stop": "STOP "}[lvl] + " " + line)
    print("A reminder, not legal advice.")
    return 0


def cmd_plugins(a):
    from . import licensing, plugins
    if a.example:
        print("Copied: %s" % (", ".join(plugins.install_examples()) or "nothing new"))
    if a.on or a.off:
        plugins.set_enabled(a.on or a.off, bool(a.on))
    on = plugins.enabled()
    found = plugins.found()
    if not found:
        print("No plugins in %s. Try: fdesigner plugins --example" % plugins.folder())
    for key, meta in found:
        print("[%s] %-18s %s" % ("on " if key in on else "off", key, meta.get("description", "")))
        print("      " + licensing.check_plugin(meta)[1])
    return 0


def cmd_aipparel(a):
    from . import aipparel, paths, sewing
    if a.ask == "setup":
        return aipparel.setup(yes=a.yes)
    if (a.ask == "status" or not a.ask) and not a.image:
        for ok, line in aipparel.check():
            print(("OK   " if ok else "FIX  ") + line)
        print("%s: %s" % aipparel.status_line()[1:])
        return 0
    kind = "image" if a.image else "occasion" if a.occasion else "editing" if a.change else "description"
    pat = sewing.load_pattern(a.change) if a.change else None
    text = "" if a.ask == "status" else a.ask
    pats = aipparel.generate(kind, text, image=a.image, pattern=pat, progress=lambda t: print("...", t))
    folder = a.to or paths.sub("AI patterns")
    os.makedirs(folder, exist_ok=True)
    for p in pats:
        dest = os.path.join(folder, sewing._safe(p["name"]) + ".hmp")
        n = 2
        while os.path.exists(dest):
            dest, n = os.path.join(folder, "%s %d.hmp" % (sewing._safe(p["name"]), n)), n + 1
        sewing.save_pattern(dest, p)
        print("Saved %s (%d pieces). Check it with a toile before cutting good fabric." % (
            dest, len(p["options"]["_panels"])))
    return 0


def cmd_records(a):
    from . import records
    con = records.connect()
    if a.export:
        print("Saved %s" % records.export_xlsx(con, a.export))
    if a.read:
        added, updated = records.import_table(con, a.table, a.read)
        print("%s: %d added, %d updated. Nothing was deleted." % (a.table, added, updated))
    low = records.low_stock(con)
    for m in low:
        print("LOW  %s %s: %g %s left (warn below %g)" % (m["kind"], m["name"], m["left"], m["unit"], m["low_alert"]))
    for kind, total in records.spending(con):
        print("     spent on %-12s %.2f this year" % (kind, total))
    if not low and not a.export and not a.read:
        print("Records: %s (open Records in the app to add materials and purchases)" % records.db_path())
    return 0


def cmd_library(a):
    from . import records
    con = records.connect()
    if a.action == "add":
        rid = records.library_add(con, a.what, source=a.source or "", license=a.license or "", tags=a.tags or "")
        print("Added as No. %d." % rid)
    elif a.action == "check":
        for lvl, line in records.library_check(con):
            print({"ok": "OK   ", "check": "CHECK", "stop": "STOP "}[lvl] + " " + line)
    else:
        for r in records.library_search(con, a.what or ""):
            print("%4d  %-10s %-36s %s" % (r["id"], r["kind"], r["title"][:36], r["license"] or "(no licence)"))
    return 0


def cmd_base_model(a):
    from . import privacy, sewing
    p = sewing.load_profile(a.profile)
    print("Saved %s: a plain mannequin from %s's measurements (no face, no scan data)." % (
        privacy.write_base_model(p["measures"], a.output), p["name"]))
    return 0


def cmd_threads(a):
    from . import inventory, stitches
    from .model import Design
    d = Design.load(a.design)
    plan = stitches.plan(d)
    for ok, line in inventory.check(plan):
        print(("OK   " if ok else "FIX  ") + line)
    total, rows = inventory.embroidery_cost(plan)
    for item, c in rows:
        print("     %-34s %s" % (item, inventory.money(c)))
    print("     %-34s %s  (set your prices in %s)" % ("In all", inventory.money(total),
                                                     inventory._file("Prices.json")))
    if a.use:
        inventory.use_up(plan)
        print("Taken off your spools.")
    return 0


def cmd_backup(a):
    from . import backup
    if a.on:
        ok = backup.install_timer(a.to) == 0
        print("Nightly backups are on (02:30), into %s." % (a.to or backup.default_target()) if ok else
              "Could not turn the timer on; run fdesigner backup by hand instead.")
        return 0 if ok else 1
    if a.off:
        backup.remove_timer()
        print("Nightly backups are off. Existing backups are kept.")
        return 0
    if a.list:
        for f in backup.list_backups(a.to):
            print("%s  (%.1f MB)" % (f, os.path.getsize(f) / 1e6))
        return 0
    if a.restore:
        print("Unpacked into %s. Your current work was not touched." % backup.restore(a.restore))
        return 0
    path = backup.run(a.to)
    print("Backed up to %s (%.1f MB)." % (path, os.path.getsize(path) / 1e6))
    return 0


def cmd_use_ai(a):
    from . import stack
    return stack.use_ai(a.address)


def cmd_share_ai(a):
    from . import stack
    return stack.share_ai(stop=a.stop, yes=a.yes)


def cmd_sizes(a):
    from . import stack
    print(stack.compare_text())
    return 0


def _data_dir(name):
    here = os.path.dirname(os.path.abspath(__file__))
    for base in (os.path.join(os.path.dirname(here), "data"), "/usr/share/fdesigner-studio", "/usr/share/hearthmark"):
        p = os.path.join(base, name)
        if os.path.isdir(p):
            return p
    raise SystemExit("Fdesigner Studio's %s folder is missing. Reinstall Fdesigner Studio." % name)


def main(argv=None):
    from . import fabrics, hoops
    p = argparse.ArgumentParser(prog="fdesigner", description="Fdesigner Studio design studio. Run with no options to open the window.")
    p.add_argument("--version", action="version", version="Fdesigner Studio %s" % __version__)
    sub = p.add_subparsers(dest="cmd")
    s = sub.add_parser("stitch", help="Make a machine embroidery file from an SVG, a picture or a .hmk design")
    s.add_argument("input")
    s.add_argument("-o", "--output", help="output file: .dst .pes .jef .exp .vp3 .xxx or .u01 (default .dst)")
    s.add_argument("--hoop", choices=[h[0] for h in hoops.HOOPS])
    s.add_argument("--fabric", choices=sorted(fabrics.FABRICS))
    s.add_argument("--size", type=float, help="longest side in millimetres")
    s.add_argument("--save", help="also save the design as a .hmk file")
    s.add_argument("--no-sheet", action="store_true", help="don't write the thread sheet PDF")
    s.set_defaults(func=cmd_stitch)
    c = sub.add_parser("check", help="List problems in a design")
    c.add_argument("input")
    c.add_argument("--hoop", choices=[h[0] for h in hoops.HOOPS])
    c.add_argument("--fabric", choices=sorted(fabrics.FABRICS))
    c.set_defaults(func=cmd_check)
    r = sub.add_parser("relief", help="Make a leather stamp, emboss plate or relief for 3D printing")
    r.add_argument("input")
    r.add_argument("-o", "--output", help="output file: .stl .3mf .obj, or .png for a 16-bit height map")
    r.add_argument("--kind", choices=["stamp", "plate", "relief"])
    r.add_argument("--size", type=float, help="longest side in millimetres")
    r.add_argument("--depth", type=float, help="design height, mm (default 1.5)")
    r.add_argument("--bevel", type=float, help="edge slope width, mm (default 0.5)")
    r.add_argument("--base", type=float, help="block thickness, mm (default 3)")
    r.add_argument("--texture", type=float, help="pattern or material texture depth, mm (default 0.3)")
    r.add_argument("--step", type=float, default=0.25, help="mesh detail, mm (default 0.25)")
    r.set_defaults(func=cmd_relief)
    sm = sub.add_parser("samples", help="Copy the sample designs to a folder")
    sm.add_argument("folder", nargs="?", default=None)
    sm.set_defaults(func=cmd_samples)
    dr = sub.add_parser("doctor", help="Check that Fdesigner Studio is installed correctly")
    dr.set_defaults(func=cmd_doctor)
    su = sub.add_parser("setup", help="Add the free programs and the local AI model for your edition (asks first)")
    su.add_argument("--edition", choices=["light", "full", "studio"])
    su.add_argument("--yes", action="store_true", help="don't ask before installing")
    su.add_argument("--with", dest="with_", action="append", choices=[p["key"] for p in __import__(
        "hearthmark.stack", fromlist=["x"]).PACKS if p["optional"]], help="add an optional pack, such as fabrics-8k")
    su.set_defaults(func=cmd_setup)
    cf = sub.add_parser("cutfile", help="Cut file for a vinyl, fabric or laser cutter (SVG, DXF or PLT)")
    cf.add_argument("design", help="a .hmk design")
    cf.add_argument("-o", "--output", required=True, help="file to write: .svg, .dxf or .plt")
    cf.add_argument("--applique", action="store_true", help="only the appliqué patches")
    cf.add_argument("--tool", choices=["blade", "laser"], default="blade")
    cf.set_defaults(func=cmd_cutfile)
    la = sub.add_parser("laser", help="G-code for a GRBL laser: engrave, cut, or both")
    la.add_argument("design")
    la.add_argument("-o", "--output", required=True)
    la.add_argument("--mode", choices=["engrave", "cut", "both"], default="engrave")
    la.add_argument("--material", choices=sorted(__import__("hearthmark.engrave", fromlist=["x"]).MATERIALS),
                    default="leather")
    la.set_defaults(func=cmd_laser)
    cv = sub.add_parser("carve", help="CNC router G-code that carves a stamp, plate or relief")
    cv.add_argument("design")
    cv.add_argument("-o", "--output", required=True)
    cv.add_argument("--rough", default="flat-3")
    cv.add_argument("--finish", default="ball-1.5")
    cv.set_defaults(func=cmd_carve)
    mo = sub.add_parser("mold", help="A mold: open mold from a .hmk, or two-part mold from an STL/3MF/OBJ")
    mo.add_argument("source")
    mo.add_argument("-o", "--output", required=True, help="mold.stl (two-part: ' top.stl' and ' bottom.stl')")
    mo.set_defaults(func=cmd_mold)
    lc = sub.add_parser("licences", aliases=["licenses"], help="Can I sell this? Check a design or a project folder")
    lc.add_argument("target")
    lc.set_defaults(func=cmd_licences)
    pl = sub.add_parser("plugins", help="List plugins, turn one on or off, or add the example")
    pl.add_argument("--on", metavar="NAME")
    pl.add_argument("--off", metavar="NAME")
    pl.add_argument("--example", action="store_true")
    pl.set_defaults(func=cmd_plugins)
    ap = sub.add_parser("aipparel", help="Experimental AI pattern maker: setup, status, or describe a garment")
    ap.add_argument("ask", nargs="?", default="status",
                    help='"setup", "status", or what you want, such as "a wrap dress with flutter sleeves"')
    ap.add_argument("--image", help="make a pattern from a photo or sketch (then the text can be empty)")
    ap.add_argument("--occasion", action="store_true", help="the text is an occasion, not a description")
    ap.add_argument("--change", metavar="PATTERN.hmp", help="change this pattern as the text says")
    ap.add_argument("--to", help="folder for the new patterns (default ~/Fdesigner/AI patterns)")
    ap.add_argument("--yes", action="store_true")
    ap.set_defaults(func=cmd_aipparel)
    rc = sub.add_parser("records", help="Materials bought, what is left, spending; Excel in and out")
    rc.add_argument("--export", metavar="FILE.xlsx")
    rc.add_argument("--read", metavar="FILE.xlsx", help="read a sheet back (adds and updates, never deletes)")
    rc.add_argument("--table", default="materials", choices=["materials", "purchases", "suppliers", "used", "library"])
    rc.set_defaults(func=cmd_records)
    lb = sub.add_parser("library", help="Digital library: add a file, search, or check licences")
    lb.add_argument("action", choices=["add", "search", "check"])
    lb.add_argument("what", nargs="?", help="file to add, or words to search for")
    lb.add_argument("--source")
    lb.add_argument("--license")
    lb.add_argument("--tags")
    lb.set_defaults(func=cmd_library)
    bm = sub.add_parser("base-model", help="A faceless mannequin from a measurement profile (OBJ or STL)")
    bm.add_argument("profile")
    bm.add_argument("-o", "--output", required=True)
    bm.set_defaults(func=cmd_base_model)
    th = sub.add_parser("threads", help="Thread each needle needs, checked against My threads, with the cost")
    th.add_argument("design", help="a .hmk design")
    th.add_argument("--use", action="store_true", help="take the thread used off your spools")
    th.set_defaults(func=cmd_threads)
    bk = sub.add_parser("backup", help="Back up your work now, or turn nightly backups on or off")
    bk.add_argument("--to", help="folder for the backups (a USB stick, for example)")
    bk.add_argument("--on", action="store_true", help="every night at 02:30")
    bk.add_argument("--off", action="store_true")
    bk.add_argument("--list", action="store_true")
    bk.add_argument("--restore", metavar="FILE", help="unpack a backup into a new folder beside your work")
    bk.set_defaults(func=cmd_backup)
    ua = sub.add_parser("use-ai", help="Use the AI on another computer (your PC), or 'local' for this one")
    ua.add_argument("address", help="the PC's address, such as 192.168.1.20, or local")
    ua.set_defaults(func=cmd_use_ai)
    sh = sub.add_parser("share-ai", help="On the PC: let the Pi use this PC's AI over the home network (asks first)")
    sh.add_argument("--stop", action="store_true", help="make it private again")
    sh.add_argument("--yes", action="store_true")
    sh.set_defaults(func=cmd_share_ai)
    sz = sub.add_parser("sizes", help="Space used by Fdesigner Studio and Tax Suite, alone and together")
    sz.set_defaults(func=cmd_sizes)
    o = sub.add_parser("open", help="Open the window, optionally with a file")
    o.add_argument("file", nargs="?")
    o.set_defaults(func=None)
    a = p.parse_args(argv)
    if a.cmd is None or a.cmd == "open":
        from .gui.app import run
        return run(getattr(a, "file", None))
    return a.func(a)
