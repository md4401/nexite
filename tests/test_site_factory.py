import re
import unittest

from brand_assets import contrast
from site_factory import fact_link, render_site
from site_templates import TEMPLATE_CSS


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
        self.assertIn('href="#servicos">Serviços</a>', output)
        self.assertIn('href="tel:+5511999991234"', output)
        self.assertNotIn("11900000000", output)

    def test_every_segment_has_three_distinct_responsive_layouts_without_images(self):
        segments = {"Barbearias": "Barbearia", "Pet shops": "Pet shop", "Clínica odontológica": "Clínica", "Restaurantes": "Restaurante"}
        rendered = {(segment, layout): render_site(make_lead(segment=segment, layout=layout))
                    for segment in segments for layout in ("classic", "editorial", "minimal")}
        self.assertEqual(len(set(rendered.values())), 12)
        for (segment, _), output in rendered.items():
            self.assertIn("@media(max-width:650px)", output)
            self.assertIn("id=\"servicos\"", output)
            self.assertIn(f'<p class="eyebrow">{segments[segment]}</p>', output)
            self.assertNotIn("<img", output)
            # The only outside address is the map link; nothing is loaded from another host.
            self.assertEqual(output.count("https://"), output.count("https://www.google.com/maps/search/"))
            self.assertIn('<dl class="quick">', output)
            self.assertIn('<nav class="dock" aria-label="Ações rápidas"><a href="tel:+5511999991234">Ligar</a>', output)
            self.assertIn('href="https://www.google.com/maps/search/?api=1&amp;query=', output)

    def test_every_confirmed_finding_has_a_place(self):
        extra = [("price", "Barba: R$ 35,00"), ("price", "Dia do noivo - R$ 180,00"), ("about", "Casa de <bairro>\ndesde sempre"),
                 ("since", "2014"), ("rating", "4,8 em 126 avaliações"), ("whatsapp", "(11) 98123-0142"),
                 ("email", "contato@exemplo.com.br"), ("booking", "https://booksy.com/pt-br/123_filhos"),
                 ("instagram", "https://www.instagram.com/barbeariaefilhos/"), ("facebook", "https://www.facebook.com/barbeariaefilhos")]
        facts = make_lead()["facts"] + [{"field": field, "value": value, "verified": True, "source": "https://booksy.com/pt-br/123_filhos"}
                                         for field, value in extra]
        for layout in ("classic", "editorial", "minimal"):
            output = render_site(make_lead(layout=layout, facts=facts, segment="Barbearias"))
            for expected in ('<h3>Barba</h3><span class="price">R$ 35,00</span>', '<h3>Dia do noivo</h3><span class="price">R$ 180,00</span>',
                             "Casa de &lt;bairro&gt;", '<p class="eyebrow">Barbearia · desde 2014</p>', "4,8 em 126 avaliações<small>Fonte: booksy.com</small>",
                             'class="btn hero-cta" href="https://booksy.com/pt-br/123_filhos" target="_blank" rel="noopener noreferrer">Agendar</a>',
                             'class="btn alt hero-alt" href="https://wa.me/5511981230142"', 'class="btn top-cta" href="https://booksy.com/pt-br/123_filhos"',
                             'class="btn alt" href="tel:+5511999991234">Ligar</a>', 'href="mailto:contato@exemplo.com.br"',
                             ">@barbeariaefilhos</a>", ">Facebook</a>", 'href="tel:+5511999991234"'):
                self.assertIn(expected, output)
        plain = render_site(make_lead())
        self.assertNotIn('id="sobre"', plain)
        self.assertIn('class="btn hero-cta" href="tel:+5511999991234">Ligar</a>', plain)

    def test_contact_links_accept_only_their_own_safe_addresses(self):
        self.assertEqual(fact_link("instagram", "@casa.teste"), ("https://www.instagram.com/casa.teste/", "@casa.teste"))
        self.assertEqual(fact_link("whatsapp", "https://wa.me/5511981230142")[0], "https://wa.me/5511981230142")
        for field, value in (("booking", "javascript:alert(1)"), ("booking", "http://booksy.com/x"), ("instagram", "https://instagram.com.evil.example/x"),
                             ("facebook", "https://user:pass@facebook.com/x"), ("whatsapp", "123"), ("email", "a@b"), ("booking", "https://x.example/a b"),
                             ("phone", "123"), ("phone", "0011999999999"), ("email", ".abc@example.com"),
                             ("email", "abc.@example.com"), ("email", "a..b@example.com")):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                fact_link(field, value)
        bad = make_lead()["facts"] + [{"field": "booking", "value": "javascript:alert(1)", "verified": True}]
        with self.assertRaises(ValueError):
            render_site(make_lead(facts=bad))
        bad_phone = [dict(fact, value="123") if fact["field"] == "phone" and fact["verified"] else fact
                     for fact in make_lead()["facts"]]
        with self.assertRaisesRegex(ValueError, "Telefone"):
            render_site(make_lead(facts=bad_phone))

    def test_presentation_prioritizes_services_and_avoids_repeating_short_bio(self):
        facts = make_lead()["facts"] + [{"field": "about", "value": "Descrição confirmada da casa.", "verified": True}]
        output = render_site(make_lead(facts=facts))
        self.assertEqual(output.count("Descrição confirmada da casa."), 1)
        self.assertNotIn('id="sobre"', output)
        self.assertIn('href="#conteudo">Pular para o conteúdo</a>', output)
        self.assertIn('<main id="conteudo" tabindex="-1">', output)
        self.assertNotIn('class="hero-mark"', output)
        facts[-1]["value"] = "Apresentação confirmada com detalhes sobre o estabelecimento. " * 8
        output = render_site(make_lead(facts=facts))
        self.assertLess(output.index('id="servicos"'), output.index('id="sobre"'))
        self.assertLess(output.index('id="sobre"'), output.index('id="visite"'))
        self.assertIn(facts[-1]["value"].strip(), output)

    def test_registry_date_is_not_presented_as_activity_start(self):
        import discovery
        facts = make_lead()["facts"] + [dict(fact, verified=True) for fact in discovery.extra_facts(
            {"registry": {"cnpj": "00000000000100", "since": "20140312"}})]
        output = render_site(make_lead(facts=facts, segment="Barbearias"))
        self.assertIn("Barbearia · CNPJ aberto em 2014", output)
        self.assertNotIn("Barbearia · desde 2014", output)

    def test_research_findings_become_suggestions_for_the_new_places(self):
        import discovery
        candidate = {"details": [{"kind": "email", "value": "a@casa.com.br", "source": "https://casa.example/contato"},
                                 {"kind": "image", "value": "https://casa.example/a.jpg", "source": "https://casa.example/"},
                                 {"kind": "rating", "value": "4,8 em 126 avaliações", "url": "https://booksy.com/pt-br/1_casa"}],
                     "sources": [{"source": "instagram", "url": "https://www.instagram.com/casa.teste/"},
                                 {"source": "instagram", "url": "https://www.instagram.com/p/abc/"}, {"source": "web", "url": "https://casa.example/"}],
                     "registry": {"cnpj": "00000000000100", "since": "20140312"},
                     "profile_bio": {"text": "Barbearia de bairro.", "source": "https://www.instagram.com/casa.teste/"}}
        found = discovery.extra_facts(candidate)
        self.assertEqual([(fact["field"], fact["value"]) for fact in found], [
            ("email", "a@casa.com.br"), ("rating", "4,8 em 126 avaliações"), ("instagram", "https://www.instagram.com/casa.teste/"),
            ("since", "2014"), ("about", "Barbearia de bairro.")])
        self.assertTrue(all(fact["verified"] is False and fact["source"] for fact in found))
        self.assertEqual(discovery.extra_facts({}), [])

    def test_segment_wording_decides_the_template_family(self):
        self.assertIn("segment-petshop", render_site(make_lead(segment="Clínica veterinária")))
        self.assertIn("segment-barbearia", render_site(make_lead(segment="Barber shop")))
        other = render_site(make_lead(segment="Tapetes"))
        self.assertIn("segment-geral", other)
        self.assertNotIn('class="eyebrow"', other)

    def test_template_colours_stay_readable(self):
        self.assertEqual(len(TEMPLATE_CSS), 12)
        for key, css in TEMPLATE_CSS.items():
            ink, muted, paper, accent, panel = (
                re.search(rf"--{token}:(#[0-9a-f]{{6}})", css).group(1) for token in ("ink", "muted", "paper", "accent", "panel"))
            with self.subTest(template=key):
                self.assertGreaterEqual(contrast(ink, paper), 7)
                for text in (ink, muted, accent):
                    for surface in (paper, panel):
                        self.assertGreaterEqual(contrast(text, surface), 4.5, (text, surface))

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
