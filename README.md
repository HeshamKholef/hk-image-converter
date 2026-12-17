<div align="center">

<img src="assets/icons/hk-image-converter-256.png" width="128" alt="HK Image Converter icon">

# 🖼️ HK Image Converter

### One photo — or a whole folder.

**Convert, edit, watermark, sign and encrypt photos — in batch, 100% locally.**
No uploads. No accounts. No tracking. Your photos never leave your computer.

[![License: MIT](https://img.shields.io/badge/License-MIT-orange.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Linux%20(Ubuntu%2FDebian)-orange.svg)](#-install)
[![Privacy](https://img.shields.io/badge/Privacy-100%25%20local-brightgreen.svg)](#-privacy)

<img src="docs/screenshot.png" width="900" alt="HK Image Converter — Convert tab with recipes, format and quality controls">

</div>

---

## ✨ Why HK Image Converter?

Most online converters handle **one file at a time**, upload your photos to a stranger's server, and beg you to pay. HK Image Converter does the opposite:

> **The golden rule: EVERYTHING works on one photo OR a whole folder.**
> Drop in 500 photos, press one button, drink your coffee. ☕

Your originals are **never overwritten or deleted** — results go to an output folder, with automatic `-1`, `-2` naming if a file already exists.

## 🚀 Features

| | |
|---|---|
| 🔁 **Convert** | JPG · PNG · WebP · BMP · TIFF · GIF · ICO (AVIF when your system supports it), recursive batch folders, keep-folder-structure, batch rename patterns (`holiday_{n:03d}`) |
| ⚡ **Recipes** | One-click presets: **Web Ready** (1920px WebP + GPS stripped + watermark), **Instagram** (1080×1080), **Print** (300 DPI TIFF), **Thumbnail** (400px) |
| 📐 **Resize & compress** | Width / height / percent / exact / fit-in-box, quality slider, **target size in KB** — "make every photo under 500 KB" |
| ✂️ **Edit** | Rotate 90/180/270, flip (mirror-selfie fix), crop to ratio, B&W / sepia / invert, brightness / contrast / saturation, blur & pixelate faces/plates, borders |
| 💧 **Watermark** | Text or logo image, 5 positions, opacity + size, live preview — stamp a whole folder at once |
| ✍️ **Signature** | Pick a copyright style (© year name, All rights reserved…) auto-built from your name; stamp author + copyright into EXIF/PNG metadata, or **strip all metadata including GPS** before sharing |
| 🔒 **Encryption** | Password-lock photos into `.hkencrypt` files with AES-256. Nobody can view them without the password… |
| 🗝 **Master Key** | …or unlock them with your personal Master Key file, even if you forgot the password (see below) |
| 🕵 **Secret message** | Hide text invisibly inside a PNG (steganography) |
| ✏️ **Batch Rename** | Rename a whole folder in an organized way — `001, 002…` or `photo_001…` — presets, prefix/separator/start/digits/suffix, sort by name/date/EXIF, **live old → new preview**, in-place with confirmation + **Undo**, or copy to output folder; never overwrites |
| 🧰 **Tools** | Favicon/ICO set generator, contact sheet, duplicate finder (never auto-deletes) |
| 📖 **Built-in documentation** | A searchable Help tab explains everything in plain language — no jargon |
| ℹ️ **About tab** | Who made it, the HeshamKholef logo, and one-click links to [GitHub](https://github.com/HeshamKholef), [heshamkholef.com](https://www.heshamkholef.com) and [hotshells.net](https://hotshells.net) |
| 🎨 **Beautiful dark UI** | HKMedia orange-on-dark design, drag & drop, thumbnails, before/after preview, progress bar + Log tab |

<div align="center">
<img src="docs/screenshot-protect.png" width="900" alt="Protect tab — password encryption and Master Key">
</div>

## 🗝 The Master Key — your spare house key

Encryption has one brutal rule: **forgotten password = photos lost forever.** No reset, no backdoor. That's what makes it real.

So HK Image Converter gives you a **Master Key**: a small key file (`hk-master-key.hkkey`) you create once and keep somewhere safe — a USB stick away from the computer is perfect.

- While a Master Key is enabled, every photo you encrypt can be unlocked **two ways**: with its password, **or** with the Master Key file.
- The app itself only stores the *public* half of the key, so the app alone can never decrypt anything — the key file must be presented.
- You can protect the key file itself with its own passphrase.
- **The most important rule, with an example:** say you encrypt your first 10 photos with only a password. *Then* you create a Master Key. Those first 10 photos can **never** be opened by the Master Key — they were locked before the key existed. The Master Key only opens photos encrypted while it was set up and enabled. **So create your Master Key FIRST**, before encrypting anything precious.
- Guard it like a house key: anyone holding the key file can open every photo it covers. Keep a backup copy in a second safe place. Losing both password **and** Master Key = photos lost forever.

## 📦 Install

### Ubuntu / Debian (.deb)

Download the latest `.deb` from the [Releases](../../releases) page, then:

```bash
sudo apt install ./hk-image-converter_1.3.0_all.deb
```

Launch **HK Image Converter** from your app grid.

### From source

```bash
git clone https://github.com/HeshamKholef/hk-image-converter.git
cd hk-image-converter
sudo apt install python3 python3-pil python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 python3-cryptography
./hk-image-converter
```

### Command line

```bash
hk-image-converter --version
hk-image-converter --self-test
hk-image-converter --convert ~/Photos ~/Photos-webp webp
```

## 🛡 Privacy

Everything is local. **No uploads, no accounts, no tracking, no network calls at all.** Passwords are never stored. Sharing photos publicly? Use *Strip metadata* so GPS location and camera data don't travel with them.

## 🧪 Tests

```bash
python3 -m unittest discover tests
```

27 headless tests cover every format, batch folders, batch rename (patterns, sort orders, collisions, two-phase in-place rename, copy mode, undo), watermark, metadata stamp/strip, encrypt→decrypt round-trips, Master Key unlock (including "old photos refuse the new key"), recipes, favicon, contact sheet, duplicates and steganography.

<div align="center">
<img src="docs/screenshot-about.png" width="900" alt="About tab — HK Media, HeshamKholef logo and GitHub links">
</div>

## 🗺 Roadmap

- [ ] AVIF / HEIC (iPhone photos) bundled support
- [ ] Paint-mask blur (brush over exactly what to hide)
- [ ] Windows & macOS builds
- [ ] Online companion tool on [heshamkholef.com](https://www.heshamkholef.com)
- [ ] More recipes (WhatsApp, Facebook cover, YouTube thumbnail…)

## 🤝 Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).

## 📄 License

[MIT](LICENSE) © 2026 Hesham Kholef / HK Media

---

<div align="center">

**Made with ❤️ by [HotShells WSP](https://hotshells.net)**

[heshamkholef.com](https://www.heshamkholef.com) · [GitHub @HeshamKholef](https://github.com/HeshamKholef) · HK Media

</div>
