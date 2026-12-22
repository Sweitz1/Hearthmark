# Installing Hearthmark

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

## Step 2: Download Hearthmark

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

You should see a line ending in `hearthmark_0.11.0_all.deb`.

## Step 4: Install it

```
sudo apt install -y ./dist/hearthmark_0.11.0_all.deb
```

You should see `Setting up hearthmark (0.11.0) ...`.

## Step 5: Check it

```
hearthmark doctor
```

Every line should start with `OK`, and the last line should say `All good.`

## Step 6 (optional): Add the extras and the AI

```
hearthmark setup
```

It suggests Light or Full for your card, lists what it will add with sizes, and asks. Type `yes`
to go ahead; apt asks for your password. If Tax Suite is on the same Pi, its AI model is reused.
Lines starting with `--` in `hearthmark doctor` are optional extras that are not installed.

## Step 7: Open it

Open the applications menu and choose **Graphics > Hearthmark**, or type `hearthmark` in the
Terminal. Your designs are kept in the `Hearthmark` folder in your home folder.

To try the samples: on the start screen, press **Open a sample design**.

## Updating later

```
cd ~/hearthmark && git pull && ./build.sh && sudo apt install -y ./dist/hearthmark_*_all.deb
```

## Removing it

```
sudo apt remove hearthmark
```

Your designs in `~/Hearthmark` are kept.
