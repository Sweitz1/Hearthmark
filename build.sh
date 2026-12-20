#!/bin/sh
# Builds dist/hearthmark_<version>_all.deb from this folder.
set -eu
cd "$(dirname "$0")"
VERSION=$(python3 -I -c "import re;print(re.search(r'__version__ = \"(.+)\"', open('hearthmark/__init__.py').read())[1])")
BUILD=build
P="$BUILD/hearthmark"
rm -rf "$BUILD"
mkdir -p "$P/DEBIAN" "$P/usr/bin" "$P/usr/lib/hearthmark" "$P/usr/share/hearthmark" \
  "$P/usr/share/applications" "$P/usr/share/icons/hicolor/scalable/apps" "$P/usr/share/mime/packages" \
  "$P/usr/share/doc/hearthmark" dist
sed "s/@VERSION@/$VERSION/" packaging/control > "$P/DEBIAN/control"
install -m 755 share/hearthmark-bin "$P/usr/bin/hearthmark"
# the program
for f in $(cd . && find hearthmark third_party -name '*.py' -o -name LICENSE); do
  install -D -m 644 "$f" "$P/usr/lib/hearthmark/$f"
done
cp -r data/samples "$P/usr/share/hearthmark/samples"
chmod 644 "$P"/usr/share/hearthmark/samples/*
install -m 644 data/hearthmark.desktop "$P/usr/share/applications/"
install -m 644 data/hearthmark.svg "$P/usr/share/icons/hicolor/scalable/apps/"
install -m 644 data/hearthmark-mime.xml "$P/usr/share/mime/packages/hearthmark.xml"
install -m 644 packaging/copyright "$P/usr/share/doc/hearthmark/copyright"
install -m 644 README.md "$P/usr/share/doc/hearthmark/"
dpkg-deb --root-owner-group -Zxz --build "$P" "dist/hearthmark_${VERSION}_all.deb"
( cd dist && sha256sum "hearthmark_${VERSION}_all.deb" > SHA256SUMS )
ls -l dist
