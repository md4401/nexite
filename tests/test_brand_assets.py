import io
import unittest

from PIL import Image

from brand_assets import MAX_BYTES, contrast, normalize_visual, process_image, selected_assets
from site_factory import render_site
from tests.test_site_factory import make_lead


def png(size=(900, 600), color=(12, 92, 65, 255)):
    output = io.BytesIO()
    Image.new("RGBA", size, color).save(output, format="PNG")
    return output.getvalue()


def kit(metadata):
    def asset(asset_id, kind):
        return {
            "id": asset_id, "kind": kind, "width": metadata["width"],
            "height": metadata["height"], "mime": metadata["mime"],
            "hash": metadata["hash"], "storage_key": metadata["storage_key"],
            "alt": f"Foto {asset_id}", "identity_confirmed": True,
            "identity_evidence": "Arquivo fornecido pelo responsável da unidade",
            "permission_confirmed": True, "permission_evidence": "Declaração de uso do responsável",
            "source_url": "https://example.invalid/reference",
        }
    return {
        "assets": [asset("logo", "logo"), asset("cover", "photo"), asset("gallery", "photo")],
        "selection": {"logo": "logo", "cover": "cover", "gallery": ["cover", "gallery"]},
        "palette": {"background": "#F7F5F0", "text": "#202821", "accent": "#217052", "panel": "#ECE7DD", "confirmed": True},
    }


class BrandAssetsTests(unittest.TestCase):
    def test_upload_is_bounded_webp_and_strips_exif(self):
        original = Image.new("RGB", (2400, 1200), "#217052")
        exif = Image.Exif()
        exif[274] = 6
        exif[0x9286] = b"secret location"
        data = io.BytesIO()
        original.save(data, "JPEG", exif=exif)
        content, meta = process_image(data.getvalue())
        with Image.open(io.BytesIO(content)) as output:
            self.assertEqual(output.format, "WEBP")
            self.assertEqual(output.size, (960, 1920))
            self.assertFalse(output.getexif())
            self.assertNotIn("exif", output.info)
        self.assertNotIn(b"secret location", content)
        self.assertEqual(meta["storage_key"], meta["hash"] + ".webp")
        self.assertFalse(meta["palette_suggestion"]["confirmed"])
        self.assertGreaterEqual(contrast(meta["palette_suggestion"]["accent"], meta["palette_suggestion"]["panel"]), 4.5)
        self.assertEqual(process_image(data.getvalue())[1]["hash"], meta["hash"])

    def test_rejects_size_pixels_animation_svg_and_corruption(self):
        image = Image.new("RGB", (5000, 4001))
        data = io.BytesIO()
        image.save(data, "PNG", compress_level=9)
        invalid = [b"x" * (MAX_BYTES + 1), data.getvalue(), b"<svg></svg>", b"not an image"]
        animation = io.BytesIO()
        Image.new("RGB", (2, 2), "red").save(animation, "WEBP", save_all=True,
                                                  append_images=[Image.new("RGB", (2, 2), "blue")], duration=100)
        invalid.append(animation.getvalue())
        for raw in invalid:
            with self.subTest(first=raw[:12]):
                with self.assertRaises(ValueError):
                    process_image(raw)

    def test_selection_needs_evidence_and_processed_file(self):
        _, meta = process_image(png())
        visual = kit(meta)
        self.assertEqual(len(selected_assets(visual)["gallery"]), 2)
        for change in (
            ("identity_confirmed", False), ("identity_evidence", ""),
            ("permission_confirmed", False), ("permission_evidence", ""),
            ("storage_key", ""), ("alt", ""),
        ):
            with self.subTest(change=change):
                broken = kit(meta)
                broken["assets"][1][change[0]] = change[1]
                with self.assertRaises(ValueError):
                    normalize_visual(broken)
        visual["selection"]["gallery"] = ["gallery"] * 7
        with self.assertRaises(ValueError):
            normalize_visual(visual)
        small = kit(meta)
        small["assets"][1]["width"] = 640
        with self.assertRaisesRegex(ValueError, "capa"):
            normalize_visual(small)

    def test_palette_and_urls_are_explicit_in_each_layout(self):
        _, meta = process_image(png())
        visual = kit(meta)
        urls = {"logo": "/assets/logo", "cover": "/assets/cover", "gallery": "/assets/gallery"}
        for layout in ("classic", "editorial", "minimal"):
            with self.subTest(layout=layout):
                lead = make_lead(layout=layout, visual=visual)
                with self.assertRaisesRegex(ValueError, "URL"):
                    render_site(lead)
                page = render_site(lead, asset_urls=urls)
                self.assertEqual(page.count("<img"), 3)
                self.assertIn('src="/assets/cover"', page)
                self.assertIn('loading="lazy"', page)
                self.assertIn('--paper:#F7F5F0', page)
                self.assertIn('href="tel:+5511999991234"', page)
                self.assertNotIn("example.invalid", page)
                self.assertNotIn("secret location", page)
        visual["palette"]["text"] = "#FFFFFF"
        with self.assertRaisesRegex(ValueError, "contraste"):
            normalize_visual(visual)
        unconfirmed = kit(meta)
        unconfirmed["palette"]["confirmed"] = False
        self.assertNotIn("--paper:#F7F5F0", render_site(make_lead(visual=unconfirmed), asset_urls=urls))
        with self.assertRaisesRegex(ValueError, "URL"):
            render_site(make_lead(visual=kit(meta)), asset_urls={**urls, "cover": "javascript:alert(1)"})


if __name__ == "__main__":
    unittest.main()
