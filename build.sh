#!/bin/sh
# Builds dist/fdesigner-studio_<version>_all.deb from this folder.
set -eu
cd "$(dirname "$0")"
VERSION=$(python3 -I -c "import re;print(re.search(r'__version__ = \"(.+)\"', open('hearthmark/__init__.py').read())[1])")
BUILD=build
NAME=fdesigner-studio
P="$BUILD/$NAME"
rm -rf "$BUILD"
mkdir -p "$P/DEBIAN" "$P/usr/bin" "$P/usr/lib/$NAME" "$P/usr/share/$NAME" \
  "$P/usr/share/applications" "$P/usr/share/icons/hicolor/scalable/apps" "$P/usr/share/mime/packages" \
  "$P/usr/share/doc/$NAME" dist
sed "s/@VERSION@/$VERSION/" packaging/control > "$P/DEBIAN/control"
install -m 755 share/fdesigner-bin "$P/usr/bin/fdesigner"
ln -s fdesigner "$P/usr/bin/hearthmark"          # the command's name before 0.14 keeps working
# the program (its Python package keeps the internal name "hearthmark")
for f in $(cd . && find hearthmark third_party -name '*.py' -o -name LICENSE -o -name plugin.json); do
  install -D -m 644 "$f" "$P/usr/lib/$NAME/$f"
done
cp -r data/samples "$P/usr/share/$NAME/samples"
chmod 644 "$P"/usr/share/$NAME/samples/*
install -m 644 data/fdesigner-studio.desktop "$P/usr/share/applications/"
install -m 644 data/fdesigner-studio.svg "$P/usr/share/icons/hicolor/scalable/apps/"
install -m 644 data/fdesigner-studio-mime.xml "$P/usr/share/mime/packages/fdesigner-studio.xml"
install -m 644 packaging/copyright "$P/usr/share/doc/$NAME/copyright"
install -m 644 README.md "$P/usr/share/doc/$NAME/"
dpkg-deb --root-owner-group -Zxz --build "$P" "dist/${NAME}_${VERSION}_all.deb"
( cd dist && sha256sum "${NAME}_${VERSION}_all.deb" > SHA256SUMS )
ls -l dist
