"""Headless tests for hkcore. Run: python3 -m unittest discover tests"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import hkcore
from PIL import Image, ImageDraw


def sample(path, size=(320, 240), color=(200, 80, 40)):
    img = Image.new("RGB", size, color)
    d = ImageDraw.Draw(img)
    d.rectangle([10, 10, size[0] // 2, size[1] // 2], fill=(30, 120, 220))
    d.ellipse([size[0] // 2, size[1] // 2, size[0] - 10, size[1] - 10],
              fill=(240, 220, 60))
    img.save(path)
    return Path(path)


class CoreTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.src = sample(self.dir / "photo.jpg")
        self.out = self.dir / "out"

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_convert_each_format(self):
        for ext in hkcore.supported_out_formats():
            p = hkcore.process_file(self.src, self.out, {"format": ext})
            self.assertTrue(p.is_file() and p.stat().st_size > 0, ext)
            with Image.open(p) as im:
                im.verify()

    def test_batch_folder_recursive_structure(self):
        sub = self.dir / "in" / "sub"
        sub.mkdir(parents=True)
        sample(self.dir / "in" / "a.jpg")
        sample(sub / "b.png", color=(10, 200, 90))
        files = hkcore.collect_files([self.dir / "in"], recursive=True)
        self.assertEqual(len(files), 2)
        for i, f in enumerate(files, 1):
            hkcore.process_file(f, self.out, {"format": "webp"}, index=i,
                                base_dir=self.dir / "in",
                                keep_structure=True)
        self.assertTrue((self.out / "a.webp").is_file())
        self.assertTrue((self.out / "sub" / "b.webp").is_file())

    def test_never_overwrites(self):
        p1 = hkcore.process_file(self.src, self.out, {"format": "png"})
        p2 = hkcore.process_file(self.src, self.out, {"format": "png"})
        self.assertNotEqual(p1, p2)
        self.assertTrue(p1.is_file() and p2.is_file())

    def test_rotate_flip(self):
        img = hkcore.load_image(self.src)
        self.assertEqual(hkcore.apply_pipeline(
            img, {"rotate": 90}).size, (240, 320))
        self.assertEqual(hkcore.apply_pipeline(
            img, {"rotate": 180}).size, (320, 240))
        flipped = hkcore.apply_pipeline(img, {"flip_h": True})
        self.assertEqual(flipped.size, (320, 240))
        # Top-left blue block must move to top-right after mirror.
        px = flipped.getpixel((300, 20))
        self.assertTrue(all(abs(a-b) < 6 for a, b in zip(px, (30,120,220))), px)

    def test_resize_modes(self):
        img = hkcore.load_image(self.src)
        self.assertEqual(hkcore.apply_pipeline(img, {
            "resize_mode": "width", "resize_w": 160}).size, (160, 120))
        self.assertEqual(hkcore.apply_pipeline(img, {
            "resize_mode": "percent", "resize_pct": 50}).size, (160, 120))
        self.assertEqual(hkcore.apply_pipeline(img, {
            "resize_mode": "exact", "resize_w": 100,
            "resize_h": 100}).size, (100, 100))
        # max never upscales
        self.assertEqual(hkcore.apply_pipeline(img, {
            "resize_mode": "max", "resize_w": 1920,
            "resize_h": 1920}).size, (320, 240))

    def test_target_size(self):
        noisy = Image.effect_noise((800, 600), 90).convert("RGB")
        noisy.save(self.dir / "noisy.jpg", quality=95)
        p = hkcore.process_file(self.dir / "noisy.jpg", self.out,
                                {"format": "jpg", "target_kb": 30})
        self.assertLessEqual(p.stat().st_size, 30 * 1024)

    def test_watermark_text_and_image(self):
        img = hkcore.load_image(self.src)
        before = img.getpixel((310, 230))
        marked = hkcore.apply_pipeline(img, {
            "watermark_mode": "text", "watermark_text": "HK",
            "watermark_opacity": 100, "watermark_size": 40})
        self.assertNotEqual(
            list(marked.crop((160, 180, 320, 240)).getdata()),
            list(img.crop((160, 180, 320, 240)).getdata()))
        logo = self.dir / "logo.png"
        Image.new("RGB", (80, 40), (255, 255, 255)).save(logo)
        marked2 = hkcore.apply_pipeline(img, {
            "watermark_mode": "image", "watermark_image": str(logo),
            "watermark_opacity": 100, "watermark_pos": "top-left"})
        self.assertEqual(marked2.getpixel((15, 15)), (255, 255, 255))
        self.assertEqual(before, img.getpixel((310, 230)))

    def test_metadata_stamp_and_strip(self):
        p = hkcore.process_file(self.src, self.out, {
            "format": "jpg", "stamp_author": "Hesham Kholef",
            "stamp_copyright": "© 2026 HK Media"})
        meta = hkcore.read_metadata(p)
        self.assertEqual(meta.get("Artist"), "Hesham Kholef")
        self.assertIn("HK Media", meta.get("Copyright", ""))
        p2 = hkcore.process_file(p, self.out, {
            "format": "jpg", "strip_metadata": True})
        meta2 = hkcore.read_metadata(p2)
        self.assertNotIn("Artist", meta2)
        png = hkcore.process_file(self.src, self.out, {
            "format": "png", "stamp_author": "Hesham Kholef"})
        self.assertEqual(hkcore.read_metadata(png).get("Author"),
                         "Hesham Kholef")

    def test_encrypt_decrypt_roundtrip_and_wrong_password(self):
        enc = hkcore.encrypt_file(self.src, self.out / "photo.jpg.hkencrypt",
                                  "correct horse")
        self.assertTrue(enc.read_bytes().startswith(b"HKC2"))
        with self.assertRaises(Exception):  # not a viewable image
            Image.open(enc).verify()
        with self.assertRaises(hkcore.WrongPassword):
            hkcore.decrypt_file(enc, self.dir / "dec", "wrong")
        dec = hkcore.decrypt_file(enc, self.dir / "dec", "correct horse")
        self.assertEqual(dec.name, "photo.jpg")
        self.assertEqual(dec.read_bytes(), self.src.read_bytes())

    def test_master_key_unlock_paths(self):
        key_path, pub, fp = hkcore.generate_master_key(
            self.dir / "hk-master-key.hkkey")
        self.assertTrue(key_path.is_file())
        pub2, fp2, protected = hkcore.read_master_public(key_path)
        self.assertEqual((pub, fp, protected), (pub2, fp2, False))
        enc = hkcore.encrypt_file(self.src, self.out / "m.jpg.hkencrypt",
                                  "pw123", master_pub=pub)
        info = hkcore.hkc_info(enc)
        self.assertTrue(info["master"])
        self.assertEqual(info["master_fingerprint"], fp)
        # Unlock via master key file (no password)
        dec = hkcore.decrypt_file(enc, self.dir / "d1",
                                  master_key_path=key_path)
        self.assertEqual(dec.read_bytes(), self.src.read_bytes())
        # Password still works
        dec2 = hkcore.decrypt_file(enc, self.dir / "d2", password="pw123")
        self.assertEqual(dec2.read_bytes(), self.src.read_bytes())
        # Wrong master key fails
        other, _pub, _fp = hkcore.generate_master_key(
            self.dir / "other.hkkey")
        with self.assertRaises(hkcore.MasterKeyError):
            hkcore.decrypt_file(enc, self.dir / "d3",
                                master_key_path=other)

    def test_no_master_file_cannot_master_unlock(self):
        key_path, _pub, _fp = hkcore.generate_master_key(
            self.dir / "k.hkkey")
        enc = hkcore.encrypt_file(self.src, self.out / "plain.jpg.hkencrypt",
                                  "pw123")  # no master_pub
        self.assertFalse(hkcore.hkc_info(enc)["master"])
        with self.assertRaises(hkcore.MasterKeyError):
            hkcore.decrypt_file(enc, self.dir / "d",
                                master_key_path=key_path)

    def test_passphrase_protected_master_key(self):
        key_path, pub, _fp = hkcore.generate_master_key(
            self.dir / "hk-master-key.hkkey", passphrase="keypass")
        _p, _f, protected = hkcore.read_master_public(key_path)
        self.assertTrue(protected)
        enc = hkcore.encrypt_file(self.src, self.out / "m.jpg.hkencrypt",
                                  "pw123", master_pub=pub)
        with self.assertRaises(hkcore.MasterKeyError):
            hkcore.decrypt_file(enc, self.dir / "d1",
                                master_key_path=key_path)
        with self.assertRaises(hkcore.MasterKeyError):
            hkcore.decrypt_file(enc, self.dir / "d2",
                                master_key_path=key_path,
                                master_passphrase="wrong")
        dec = hkcore.decrypt_file(enc, self.dir / "d3",
                                  master_key_path=key_path,
                                  master_passphrase="keypass")
        self.assertEqual(dec.read_bytes(), self.src.read_bytes())

    def test_rename_pattern(self):
        self.assertEqual(
            hkcore.rename_for("holiday_{n:03d}", "x.jpg", 7, "webp"),
            "holiday_007.webp")
        self.assertEqual(
            hkcore.rename_for("{name}-web", "beach.png", 1, "jpg"),
            "beach-web.jpg")

    def test_recipes(self):
        for name, recipe in hkcore.RECIPES.items():
            p = hkcore.process_file(self.src, self.out, dict(recipe))
            self.assertTrue(p.is_file(), name)
        insta = hkcore.process_file(self.src, self.out,
                                    dict(hkcore.RECIPES["Instagram"]))
        with Image.open(insta) as im:
            self.assertEqual(im.size, (1080, 1080))

    def test_crop_filter_border_blur(self):
        img = hkcore.load_image(self.src)
        self.assertEqual(hkcore.apply_pipeline(
            img, {"crop_ratio": "1:1"}).size, (240, 240))
        bw = hkcore.apply_pipeline(img, {"filter": "bw"})
        r, g, b = bw.getpixel((20, 20))
        self.assertEqual(r, g); self.assertEqual(g, b)
        sepia = hkcore.apply_pipeline(img, {"filter": "sepia"})
        self.assertEqual(sepia.size, (320, 240))
        bordered = hkcore.apply_pipeline(img, {"border_px": 10,
                                               "border_color": "#ff0000"})
        self.assertEqual(bordered.size, (340, 260))
        self.assertEqual(bordered.getpixel((2, 2)), (255, 0, 0))
        blurred = hkcore.apply_pipeline(img, {
            "blur_mode": "pixelate", "blur_strength": 12})
        self.assertNotEqual(list(blurred.getdata()), list(img.getdata()))

    # ------------------------------------------------ batch rename tool
    def test_batch_rename_name_patterns(self):
        n = hkcore.batch_rename_name
        self.assertEqual(n("", "none", 1, 3, "", ".jpg"), "001.jpg")
        self.assertEqual(n("photo", "none", 2, 3, "", ".jpg"),
                         "photo002.jpg")
        self.assertEqual(n("photo", "_", 7, 3, "", "jpg"),
                         "photo_007.jpg")
        self.assertEqual(n("IMG", "_", 1, 4, "", ".jpeg"),
                         "IMG_0001.jpeg")  # extension preserved
        self.assertEqual(n("holiday", "-", 12, 2, "", ".PNG"),
                         "holiday-12.PNG")
        self.assertEqual(n("photo", "space", 3, 1, "web", ".webp"),
                         "photo 3 web.webp")
        self.assertEqual(n("", "_", 5, 3, "", ".jpg"), "005.jpg")
        # Illegal characters are stripped from prefix/suffix.
        self.assertEqual(n("a/b:c", "_", 1, 3, "", ".jpg"),
                         "abc_001.jpg")

    def test_batch_rename_sort_orders(self):
        import os
        a = sample(self.dir / "b.jpg"); b = sample(self.dir / "a.jpg")
        c = sample(self.dir / "c.jpg")
        os.utime(a, (1000, 1000)); os.utime(b, (3000, 3000))
        os.utime(c, (2000, 2000))
        files = [a, b, c]
        self.assertEqual([f.name for f in
                          hkcore.sort_for_rename(files, "name")],
                         ["a.jpg", "b.jpg", "c.jpg"])
        self.assertEqual([f.name for f in
                          hkcore.sort_for_rename(files, "modified")],
                         ["b.jpg", "c.jpg", "a.jpg"])
        # Date taken: EXIF beats mtime, missing EXIF falls back to mtime.
        ex = Image.new("RGB", (60, 40), (9, 9, 9))
        exif = Image.Exif(); exif[306] = "2020:01:02 03:04:05"
        ex.save(self.dir / "taken.jpg", exif=exif.tobytes())
        os.utime(self.dir / "taken.jpg", (9999999, 9999999))
        os.utime(b, (1800000000, 1800000000))  # no EXIF -> mtime (2027)
        order = [f.name for f in hkcore.sort_for_rename(
            [b, self.dir / "taken.jpg"], "taken")]
        self.assertEqual(order[0], "taken.jpg")

    def test_batch_rename_plan_collisions_and_skips(self):
        sample(self.dir / "x.jpg"); sample(self.dir / "y.jpg")
        (self.dir / "notes.txt").write_text("hi")
        sample(self.dir / "photo_001.jpg")  # exists, not in batch
        plan = hkcore.plan_batch_rename(
            [self.dir / "x.jpg", self.dir / "y.jpg",
             self.dir / "notes.txt"],
            prefix="photo", separator="_", digits=3)
        self.assertEqual([i["new_name"] for i in plan["items"]],
                         ["photo_001.jpg", "photo_002.jpg"])
        self.assertIn("already exists", plan["items"][0]["conflict"])
        self.assertIsNone(plan["items"][1]["conflict"])
        self.assertEqual([p.name for p in plan["skipped"]], ["notes.txt"])
        # Copy mode: existing file in the output folder = conflict.
        self.out.mkdir(parents=True, exist_ok=True)
        sample(self.out / "001.jpg")
        plan2 = hkcore.plan_batch_rename(
            [self.dir / "x.jpg", self.dir / "y.jpg"], prefix="",
            digits=3, mode="copy", output_dir=self.out)
        self.assertIn("already exists", plan2["items"][0]["conflict"])
        self.assertIsNone(plan2["items"][1]["conflict"])

    def test_batch_rename_inplace_two_phase_and_undo(self):
        # 001 -> 002 while 002 -> 003: the first target IS the second
        # source. Two-phase rename must not clobber either photo.
        a = sample(self.dir / "001.jpg", color=(255, 0, 0))
        b = sample(self.dir / "002.jpg", color=(0, 0, 255))
        a_bytes, b_bytes = a.read_bytes(), b.read_bytes()
        plan = hkcore.plan_batch_rename([a, b], prefix="", digits=3,
                                        start=2)
        self.assertTrue(all(i["conflict"] is None
                            for i in plan["items"]))
        result = hkcore.execute_batch_rename(plan, mode="inplace")
        self.assertEqual(len(result["done"]), 2)
        self.assertEqual((self.dir / "002.jpg").read_bytes(), a_bytes)
        self.assertEqual((self.dir / "003.jpg").read_bytes(), b_bytes)
        self.assertFalse((self.dir / "001.jpg").exists())
        hkcore.undo_batch_rename(result["done"])
        self.assertEqual((self.dir / "001.jpg").read_bytes(), a_bytes)
        self.assertEqual((self.dir / "002.jpg").read_bytes(), b_bytes)
        self.assertFalse((self.dir / "003.jpg").exists())

    def test_batch_rename_copy_mode_and_extension(self):
        a = sample(self.dir / "IMG_9.jpeg")
        b = sample(self.dir / "IMG_10.PNG")
        plan = hkcore.plan_batch_rename(
            [b, a], prefix="holiday", separator="-", digits=3,
            mode="copy", output_dir=self.out)
        result = hkcore.execute_batch_rename(plan, mode="copy")
        self.assertEqual(sorted(p.name for _o, p in result["done"]),
                         ["holiday-001.PNG", "holiday-002.jpeg"])
        self.assertTrue(a.is_file() and b.is_file())  # originals kept
        # Copy mode never overwrites an existing target.
        again = hkcore.execute_batch_rename(plan, mode="copy")
        self.assertEqual(again["done"], [])
        self.assertEqual(len(again["skipped"]), 2)


    def test_ico_and_favicon(self):
        made = hkcore.make_favicon(self.src, self.out)
        ico = [p for p in made if p.suffix == ".ico"][0]
        with Image.open(ico) as im:
            self.assertIn((32, 32), im.info.get("sizes", {(32, 32)}))
        self.assertTrue(any(p.name == "favicon-512.png" for p in made))

    def test_contact_sheet(self):
        files = [sample(self.dir / f"f{i}.jpg",
                        color=(i * 40 % 255, 100, 150)) for i in range(6)]
        sheet = hkcore.contact_sheet(files, self.out / "sheet.jpg",
                                     cols=3, thumb=100)
        with Image.open(sheet) as im:
            self.assertEqual(im.width, 300)
            self.assertEqual(im.height, 2 * 128)

    def test_duplicates(self):
        a = sample(self.dir / "a.jpg")
        shutil.copy(a, self.dir / "a-copy.jpg")
        sample(self.dir / "different.jpg", color=(1, 2, 3))
        groups = hkcore.find_duplicates(
            hkcore.collect_files([self.dir], recursive=False))
        flat = [p.name for g in groups for p in g]
        self.assertIn("a.jpg", flat)
        self.assertIn("a-copy.jpg", flat)

    def test_hkencrypt_extension_and_legacy_hkc(self):
        enc = hkcore.encrypt_file(self.src, self.out / "photo.jpg",
                                  "pw1234")
        self.assertEqual(enc.suffix, ".hkencrypt")
        self.assertTrue(hkcore.is_encrypted_file(enc))
        self.assertTrue(hkcore.is_encrypted_file("old.jpg.hkc"))
        dec = hkcore.decrypt_file(enc, self.dir / "d1", password="pw1234")
        self.assertEqual(dec.name, "photo.jpg")  # original name restored
        # v1.0 .hkc files still decrypt (same content, old extension).
        legacy = self.out / "photo.jpg.hkc"
        legacy.write_bytes(enc.read_bytes())
        dec2 = hkcore.decrypt_file(legacy, self.dir / "d2",
                                   password="pw1234")
        self.assertEqual(dec2.read_bytes(), self.src.read_bytes())

    def test_copyright_presets(self):
        presets = hkcore.copyright_presets("Hesham Kholef", year=2026)
        lines = [line for _sid, line in presets]
        self.assertIn("© 2026 Hesham Kholef", lines)
        self.assertIn("Copyright © 2026 Hesham Kholef. "
                      "All rights reserved.", lines)
        self.assertIn("© Hesham Kholef", lines)
        self.assertEqual(
            hkcore.format_copyright("name_c_year", "Hesham Kholef", 2026),
            "Hesham Kholef © 2026")
        self.assertIn("Your Name",
                      hkcore.format_copyright("c_year_name", "", 2026))

    def test_stego_roundtrip(self):
        png = sample(self.dir / "cover.png", size=(200, 200))
        hidden = hkcore.stego_hide(png, self.out / "secret.png",
                                   "Merlin was here 🐉")
        self.assertEqual(hkcore.stego_extract(hidden),
                         "Merlin was here 🐉")
        with self.assertRaises(ValueError):
            hkcore.stego_extract(png)


    def test_draft_load_and_image_size(self):
        big = sample(self.dir / "big.jpg", size=(2400, 1600))
        self.assertEqual(hkcore.image_size(big), (2400, 1600))
        img = hkcore.load_image(big, draft_size=(184, 184))
        img.thumbnail((92, 92))
        self.assertLessEqual(max(img.size), 92)
        full = hkcore.load_image(big)
        self.assertEqual(full.size, (2400, 1600))

if __name__ == "__main__":
    unittest.main(verbosity=2)
