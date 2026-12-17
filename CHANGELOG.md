# Changelog

## 1.3.0 — 2026-12-17

A proper home inside the app. ℹ️

- ℹ️ **New About tab** (after Help): app hero with icon, version and
  feature highlights, the HeshamKholef logo, and links to
  [heshamkholef.com](https://www.heshamkholef.com),
  [hotshells.net](https://hotshells.net) and GitHub.
- 🐙 **GitHub front and centre**: follow
  [@HeshamKholef](https://github.com/HeshamKholef) for more free
  HK Media apps, star the repository, or report an issue — one
  click from inside the app. (Links open in your browser; the app
  itself still makes zero network calls.)

## 1.2.1 — 2026-12-17

Freeze fix #2, from real user testing. 🐛

- 🐛 Fixed the app freezing ("Is Not Responding") when adding a
  folder of big camera photos: thumbnails and the preview were being
  decoded at full resolution on the UI thread (150 large photos =
  ~37 seconds frozen). Thumbnails, preview rendering, folder
  scanning and the Batch Rename preview plan now run in background
  threads with debounced refreshes; the photo list builds in small
  chunks and the count badge reacts instantly. The window stays
  responsive no matter how big the folder is.
- 🛡 Hardened every chip/tool-card toggle against re-entrant signal
  loops (clicking the already-active chip/card is now a silent
  no-op), batched log updates, debounced Help search.

## 1.2.0 — 2026-12-17

Hesham's call: out with the pointless, in with the useful. ✏️

- ✏️ **New Batch Rename tool** (first card in Tools): rename a whole
  folder of photos in an organized way — `001, 002, 003…`,
  `photo001…`, `photo_001…`, `IMG_0001…`, `holiday-001…` presets, or
  build your own pattern (prefix, separator, start number, digits,
  suffix). Sort by name, date modified, or date taken (EXIF).
  **Live preview** shows every old name → new name with clash
  warnings before you commit. Rename in place (confirmation dialog +
  **Undo rename** afterwards) or copy to the output folder with the
  new names. Extensions always kept, existing files never
  overwritten (two-phase rename), non-photos left untouched.
- 🗑 Removed the Images→PDF and PDF→images tools and the PDF convert
  format — pointless, per Hesham. The app no longer needs poppler.

## 1.1.1 — 2026-12-17

Bug fix from real user testing. 🐛

- 🐛 Fixed a freeze when choosing a copyright style in the Signature
  tab: the dropdown model was being replaced from inside its own
  selection handler. Selection now only updates the preview; author
  name edits refresh style labels debounced, in place.

## 1.1.0 — 2026-12-17

UI fix pass from real user testing. 🎨

- 🎨 Darker, muted, corporation-level design: refined buttons and tabs
  (no more bright pills), title top-left, plain Help link
- ✂️ Edit tab rebuilt: rotate/flip buttons, crop & filter chips, and an
  **Apply edits** button; Watermark and Signature got Apply buttons too
- ✍️ Copyright style presets auto-built from the author name
  (© year name / Copyright © year name. All rights reserved / …)
- 🔒 Protect tab split into clear Encrypt / Decrypt sections;
  encrypted files now use the **`.hkencrypt`** extension
  (old `.hkc` files still unlock; original filename restored)
- 🧰 Tools is now a card grid — pick a card, press Run
- 📋 Activity log moved to its own Log tab
- 📄 Images→PDF verified as a real PDF (one photo per page, validated
  output); PDF→images verified working with poppler

## 1.0.0 — 2026-12-17

First public release. 🎉

- 🔁 Convert JPG/PNG/WebP/BMP/TIFF/GIF/ICO — one photo or a whole folder,
  recursive batch, keep-folder-structure, rename patterns, never overwrites
- ⚡ Recipes: Web Ready, Instagram, Print, Thumbnail
- 📐 Resize (width/height/percent/exact/max), quality, target-size KB
- ✂️ Rotate, flip, crop ratios, filters, brightness/contrast/saturation,
  blur/pixelate, borders
- 💧 Batch watermark (text or logo, position/opacity/size, live preview)
- ✍️ EXIF/PNG signature stamp, metadata strip (GPS privacy), metadata viewer
- 🔒 AES-256 password encryption to `.hkc` (envelope encryption,
  PBKDF2-HMAC-SHA256, originals never auto-deleted)
- 🗝 Master Key file (X25519): unlock photos encrypted while it was enabled,
  even if the password is forgotten; optional passphrase on the key file
- 🕵 Secret message steganography in PNG
- 🧰 Images→PDF, PDF→images, favicon/ICO set, contact sheet, duplicate finder
- 📖 Searchable built-in documentation with plain-language explanations
- 🎨 HKMedia dark UI: drag & drop, thumbnails, before/after preview,
  progress bar + activity log, settings persistence
- 📦 .deb packaging + GitHub Actions release workflow
