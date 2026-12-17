# Contributing to HK Image Converter

Thanks for helping! 🐉

## Ground rules

- **100% local, always.** No network calls, no telemetry, no accounts.
- **Never destroy user data.** Originals are never overwritten or deleted
  by the app; duplicate finder lists, it never deletes.
- **Crypto stays honest.** Envelope encryption only, no home-rolled
  ciphers, no stored passwords, warnings stay loud and plain-language.
- **Plain language UI.** If a first-time user could be confused, add
  helper text and a Help-tab entry.

## Development

```bash
sudo apt install python3 python3-pil python3-gi gir1.2-gtk-4.0 \
  gir1.2-adw-1 python3-cryptography
./hk-image-converter          # run the app
python3 -m unittest discover tests   # 20 headless core tests
./build-deb.sh 1.0.0          # build the .deb into dist/
```

Core logic lives in `hkcore.py` (headless, tested); the GTK4/libadwaita
UI lives in `hk-image-converter`. Keep new image operations in the core
with a test, then wire them into the UI.

## Pull requests

Small, focused PRs with a test for core changes. Screenshots for UI
changes, please — we care how it looks. ✨
