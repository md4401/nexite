import unittest

from site_factory import render_site


def make_lead(**changes):
    lead = {
        "name": "Barbearia & Filhos",
        "layout": "classic",
        "demo": False,
        "content_version": 3,
        "approval": {"content_version": 3},
        "facts": [
            {"field": "name", "value": "Barbearia & Filhos", "verified": True},
            {"field": "address", "value": "Rua das Flores, 42", "verified": True},
            {"field": "services", "value": "Corte <clássico>", "verified": True},
            {"field": "services", "value": "Barba", "verified": True},
            {"field": "phone", "value": "+55 (11) 99999-1234", "verified": True},
            {"field": "hours", "value": "Segunda a sexta, 9h às 18h", "verified": True},
            {"field": "phone", "value": "11900000000", "verified": False},
        ],
    }
    lead.update(changes)
    return lead


class SiteFactoryTests(unittest.TestCase):
    def test_preview_escapes_confirmed_content_and_marks_noindex(self):
        output = render_site(make_lead())
        self.assertIn("<h1>Barbearia &amp; Filhos</h1>", output)
        self.assertIn("Corte &lt;clássico&gt;", output)
        self.assertNotIn("Corte <clássico>", output)
        self.assertIn('content="noindex,nofollow,noarchive"', output)
        self.assertIn("DEMONSTRAÇÃO", output)
        self.assertIn('href="#servicos">Serviços ↗</a>', output)
        self.assertIn('href="tel:+5511999991234"', output)
        self.assertNotIn("11900000000", output)

    def test_layouts_are_distinct_and_responsive_without_images(self):
        rendered = [render_site(make_lead(layout=layout)) for layout in ("classic", "editorial", "minimal")]
        self.assertEqual(len(set(rendered)), 3)
        for output in rendered:
            self.assertIn("@media(max-width:650px)", output)
            self.assertIn("id=\"servicos\"", output)
            self.assertNotIn("<img", output)
            self.assertNotIn("https://", output)
        self.assertIn("border-radius:180px", rendered[0])
        self.assertIn("font:400 clamp(60px", rendered[1])
        self.assertIn(".hero-mark{display:none}", rendered[2])

    def test_missing_unverified_and_conflicting_essentials_are_rejected(self):
        for field in ("name", "address", "services"):
            with self.subTest(field=field):
                lead = make_lead(facts=[fact for fact in make_lead()["facts"] if fact["field"] != field])
                with self.assertRaises(ValueError):
                    render_site(lead)
        lead = make_lead(facts=[dict(fact, verified=False) if fact["field"] == "address" else fact
                                for fact in make_lead()["facts"]])
        with self.assertRaisesRegex(ValueError, "address"):
            render_site(lead)
        lead = make_lead(facts=make_lead()["facts"] + [
            {"field": "address", "value": "Rua diferente, 100", "verified": True},
        ])
        with self.assertRaisesRegex(ValueError, "conflitantes"):
            render_site(lead)

    def test_final_requires_current_approval_and_rejects_demo(self):
        lead = make_lead(approval=None)
        with self.assertRaisesRegex(ValueError, "aprovação"):
            render_site(lead, final=True)
        lead["approval"] = {"content_version": 2}
        with self.assertRaisesRegex(ValueError, "aprovação"):
            render_site(lead, final=True)
        lead["approval"] = {"content_version": 3}
        final = render_site(lead, final=True)
        self.assertIn('content="index,follow"', final)
        self.assertNotIn("DEMONSTRAÇÃO", final)
        lead["demo"] = True
        with self.assertRaisesRegex(ValueError, "fictício"):
            render_site(lead, final=True)
        preview = render_site(lead)
        self.assertIn("EXEMPLO FICTÍCIO", preview)

    def test_final_metadata_and_layout_validation(self):
        output = render_site(make_lead(), final=True)
        self.assertIn("<title>Barbearia &amp; Filhos | Serviços e endereço</title>", output)
        self.assertIn("Rua das Flores, 42", output)
        with self.assertRaisesRegex(ValueError, "Layout inválido"):
            render_site(make_lead(layout="unknown"))


if __name__ == "__main__":
    unittest.main()
