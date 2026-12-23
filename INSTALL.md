# Installing Fdesigner Studio

Fdesigner Studio was called Hearthmark before version 0.14. Installing it replaces the
hearthmark package; your files and the `~/Hearthmark` folder keep working, and the old
`hearthmark` command still works too.

These steps are for **Raspberry Pi OS 64-bit (Debian 13 "trixie")** and **Ubuntu 25.04 or newer**.
Do them one at a time. Each step says what you should see.

Open a Terminal window first (on Raspberry Pi OS: the black screen icon in the top bar).

## Step 1: Get the build tools and libraries

Copy this line, paste it into the Terminal, and press Enter. Type your password if asked
(nothing shows while you type; that is normal).

```
sudo apt update && sudo apt install -y git python3-pyside6.qtwidgets python3-shapely python3-numpy python3-pil python3-reportlab
```

You should see lines scrolling past, ending without the word `E:` (an error). It can take a few
minutes on a Pi.

## Step 2: Download Fdesigner Studio

```
cd ~ && git clone https://github.com/Sweitz1/hearthmark.git
```

You should see `Cloning into 'hearthmark'...` and then `done`. If the repository is still
private, GitHub asks you to sign in; use a personal access token as the password, or download
the ZIP from the GitHub page instead and unzip it into your home folder.

## Step 3: Build the package

```
cd ~/hearthmark && ./build.sh
```

You should see a line ending in `fdesigner-studio_0.20.0_all.deb`.

## Step 4: Install it

```
sudo apt install -y ./dist/fdesigner-studio_0.20.0_all.deb
```

You should see `Setting up fdesigner-studio (0.20.0) ...`. If you had Hearthmark, apt first says
`The following packages will be REMOVED: hearthmark`. That is expected: only the old program goes,
your files stay.

## Step 5: Check it

```
fdesigner doctor
```

Every line should start with `OK`, and the last line should say `All good.`

## Step 6 (optional): Add the extras and the AI

```
fdesigner setup
```

It suggests Light or Full for your card, lists what it will add with sizes, and asks. Type `yes`
to go ahead; apt asks for your password. If Tax Suite is on the same Pi, its AI model is reused.
Lines starting with `--` in `fdesigner doctor` are optional extras that are not installed.

## Step 7: Open it

Open the applications menu and choose **Graphics > Fdesigner Studio**, or type `fdesigner` in the
Terminal. Your designs are kept in the `Fdesigner` folder in your home folder (or in `Hearthmark`, if
you had it before).

To try the samples: on the start screen, press **Open a sample design**.

## On the Ubuntu PC: the Studio edition

Do Steps 1 to 5 on the PC first. Then:

1. Check the graphics card driver:
   ```
   nvidia-smi
   ```
   You should see a table with your card's name (for example `GeForce RTX 5060`) and `8151MiB`.
   If it says `command not found`, run `sudo ubuntu-drivers install`, restart the PC, and try again.
2. Set up the Studio edition (about 29 GB; it shows every part and its size, then asks):
   ```
   fdesigner setup --edition studio
   ```
   The materials download can take hours. If it stops, run the same command again; it carries on.
3. Optional, to let the Pi use this PC's AI:
   ```
   fdesigner share-ai
   ```
   It ends with a line like `On the Pi, run: fdesigner use-ai 192.168.1.20`. Run that on the Pi.

## Updating later

```
cd ~/hearthmark && git pull && ./build.sh && sudo apt install -y ./dist/fdesigner-studio_*_all.deb
```

## Removing it

```
sudo apt remove fdesigner-studio
```

Your designs in `~/Fdesigner` (or `~/Hearthmark`) are kept.
