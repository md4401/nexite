import unittest

from research_quality import (
    confidence_priority,
    identity_assessment,
    identity_match,
    site_assessment,
    source_kind,
)


CITY = "Osasco - SP"
NAME = "Barbearia Horizonte"
SITE = "https://horizonte.example/"
PROFILE = "https://instagram.com/horizonte/"


def source(url=SITE, title=NAME, snippet="Barbearia Horizonte em Osasco"):
    return {"url": url, "title": title, "snippet": snippet, "source": "web", "access": "read"}


def candidate(**changes):
    value = {
        "name": NAME,
        "city": CITY,
        "sources": [{"url": PROFILE, "title": NAME, "snippet": "Barbearia Horizonte em Osasco", "source": "instagram", "access": "read"}],
        "facts": [
            {"field": "name", "value": NAME, "source": PROFILE},
            {"field": "address", "value": "Rua das Flores, 100, Osasco - SP", "source": PROFILE},
        ],
        "website_check_complete": True,
        "site_checks": [
            {"purpose": "site", "status": "completed", "query": "site 1"},
            {"purpose": "site", "status": "completed", "query": "site 2"},
        ],
    }
    value.update(changes)
    return value


def lead(**changes):
    value = {
        "name": NAME,
        "city": CITY,
        "facts": [
            {"field": "address", "value": "Rua das Flores, 100, Osasco", "verified": True},
        ],
    }
    value.update(changes)
    return value


def owned_candidate():
    page = source(SITE, snippet="Osasco - SP") | {
        "page_identity_facts": {"name": NAME, "city": "Osasco", "address": "Rua das Flores, 100"},
    }
    return candidate(sources=candidate()["sources"] + [page], website_evidence=[{
        "url": SITE, "source": SITE, "kind": "identity_match", "confirmed": True,
    }])


class ResearchQualityTests(unittest.TestCase):
    def test_identity_match_is_conservative_and_preserves_branch_units(self):
        cases = [
            (candidate(place_id="place-1"), lead(place_id="place-1", discovery={"place_id": "place-1"}), "same"),
            (candidate(place_id="place-1"), lead(place_id="place-2", discovery={"place_id": "place-2"}), "different"),
            (candidate(name="Barbearia Estação", place_id="place-1"),
             lead(name="Barbearia Horizonte", place_id="place-1", discovery={"place_id": "place-1"}), "different"),
            (candidate(facts=[{"field": "address", "value": "R. das Flores, 100, Osasco"}]),
             lead(facts=[{"field": "address", "value": "Rua das Flores 100"}]), "same"),
            (candidate(facts=[{"field": "address", "value": "Rua das Flores, 100, sala 3"}]),
             lead(facts=[{"field": "address", "value": "Rua das Flores, 100, sala 4"}]), "different"),
            (candidate(facts=[]), lead(facts=[]), "ambiguous"),
            (candidate(facts=[{"field": "phone", "value": "(11) 99999-1234"}]),
             lead(facts=[{"field": "phone", "value": "5511999991234"}]), "ambiguous"),
            (candidate(name="Barbearia Estação", facts=[{"field": "phone", "value": "11999991234"}]),
             lead(name="Barbearia Horizonte", facts=[{"field": "phone", "value": "11999991234"}]), "different"),
            (candidate(city="Carapicuíba - SP"), lead(), "different"),
            (candidate(facts=[{"field": "address", "value": "Rua das Flores 100"},
                              {"field": "phone", "value": "11999990000"}]),
             lead(facts=[{"field": "address", "value": "Rua das Flores 100"},
                         {"field": "phone", "value": "11999991111"}]), "ambiguous"),
            (candidate(facts=[{"field": "address", "value": "Rua das Flores 100"}]),
             lead(facts=[{"field": "address", "value": "Rua das Flores 100"}]), "same"),
        ]
        for result, existing, expected in cases:
            with self.subTest(expected=expected, candidate=result, lead=existing):
                self.assertEqual(identity_match(result, existing, CITY), expected)

    def test_identity_assessment_requires_primary_full_address_and_ratings(self):
        one_source = candidate()
        two_sources = candidate(sources=[candidate()["sources"][0], {
            "url": "https://facebook.com/horizonte", "title": NAME, "snippet": "Osasco - SP", "source": "facebook", "access": "read",
        }])
        concatenated_profile = candidate(
            name="Barbearia Farol de Teste",
            sources=[{
                "url": "https://instagram.com/farolteste/", "title": "Barbearia Farol de Teste",
                "snippet": "", "source": "instagram", "access": "read",
                "page_identity_facts": {"name": "Barbearia Farol de Teste", "city": "Osasco",
                                        "address": "Rua Exemplo, 123"},
            }],
            facts=[
                {"field": "name", "value": "Barbearia Farol de Teste", "source": "https://instagram.com/farolteste/"},
                {"field": "address", "value": "Rua Exemplo, 123", "source": "https://instagram.com/farolteste/"},
            ],
        )
        conflicting_units = candidate(
            sources=candidate()["sources"] + [source(snippet="Osasco - SP") | {
                "page_identity_facts": {"name": NAME, "city": "Osasco", "address": "Rua das Flores, 220"},
            }],
        )
        long_snippet_page_name = candidate(
            sources=[{
                "url": PROFILE, "title": "Perfil oficial", "snippet": "Informações e novidades " * 20,
                "source": "instagram", "access": "read",
                "page_identity_facts": {"name": NAME, "city": "Osasco", "address": "Rua das Flores, 100"},
            }],
            facts=[{"field": "address", "value": "Rua das Flores, 100", "source": PROFILE}],
        )
        phone_conflict_same_branch = candidate(
            sources=candidate()["sources"] + [source(snippet="Osasco - SP") | {
                "page_identity_facts": {"name": NAME, "city": "Osasco", "address": "Rua das Flores, 100",
                                        "phone": "(11) 99999-2222"},
            }],
            facts=candidate()["facts"] + [
                {"field": "phone", "value": "(11) 99999-1111", "source": PROFILE},
                {"field": "address", "value": "Rua das Flores, 100, Osasco", "source": SITE},
            ],
        )
        cases = [
            (one_source, "supported", "medium"),
            (two_sources, "supported", "high"),
            (concatenated_profile, "supported", "medium"),
            (candidate(facts=[{"field": "name", "value": NAME, "source": SITE}], sources=[source()]),
             "insufficient", "low"),
            (candidate(identity_conflicts=["unit" ]), "ambiguous", "low"),
            (conflicting_units, "ambiguous", "low"),
            (long_snippet_page_name, "supported", "medium"),
            (phone_conflict_same_branch, "supported", "medium"),
            (candidate(name="Barbearia"), "insufficient", "low"),
            (candidate(facts=[{"field": "name", "value": NAME, "source": SITE},
                              {"field": "address", "value": "Rua das Flores, 100, Carapicuíba", "source": SITE}]),
             "insufficient", "low"),
        ]
        for record, status, confidence in cases:
            with self.subTest(status=status, confidence=confidence):
                result = identity_assessment(record, CITY)
                self.assertEqual((result["status"], result["confidence"]), (status, confidence))

    def test_site_assessment_separates_owned_possible_directory_and_unknown(self):
        confirmed = owned_candidate()
        cases = [
            (confirmed, "with_site"),
            (candidate(website_evidence=[{
                "url": SITE, "source": SITE, "kind": "domain_match", "confirmed": True,
            }]), "possible_site"),
            (candidate(website_evidence=[{
                "url": SITE, "source": "https://instagram.com/horizonte/", "kind": "official_link", "confirmed": True,
            }]), "possible_site"),
            (candidate(website_evidence=[{
                "url": SITE, "source": SITE, "kind": "identity_match", "confirmed": True,
            }]), "possible_site"),
            (candidate(website_candidates=[SITE]), "possible_site"),
            (candidate(website_candidates=["https://booksy.com/pt-br/horizonte"]), "no_site_found"),
            (candidate(website_candidates=["https://directory.example/horizonte"]), "no_site_found"),
            (candidate(sources=[source("https://estilo1945.example/") | {
                "page_identity_facts": {"name": NAME, "city": "Osasco", "address": "Rua das Flores, 100"},
            }]), "possible_site"),
            (candidate(sources=[source("https://booksy.com/pt-br/horizonte") | {
                "page_identity_facts": {"name": NAME, "city": "Osasco", "address": "Rua das Flores, 100"},
            }]), "no_site_found"),
            (candidate(sources=[source("https://estilo1945.example/") | {
                "page_identity_facts": {"name": "Barbearia Estação", "city": "Osasco", "address": "Rua das Flores, 100"},
            }]), "no_site_found"),
            (candidate(website_check_complete=False), "unresolved"),
            (candidate(site_checks=[]), "unresolved"),
        ]
        for record, expected in cases:
            with self.subTest(expected=expected, record=record):
                self.assertEqual(site_assessment(record, CITY)["status"], expected)

    def test_source_kind_classifies_known_hosts_and_paths(self):
        cases = [
            ("https://instagram.com/horizonte", "social"),
            ("https://facebook.com/horizonte", "social"),
            ("https://booksy.com/pt-br/horizonte", "booking"),
            ("https://appbarber.com.br/horizonte", "booking"),
            ("https://linktr.ee/horizonte", "hub"),
            ("https://horizonte.carrd.co/", "web"),
            ("https://wa.me/5511999991234", "hub"),
            ("https://maps.google.com/place/horizonte", "directory"),
            ("https://guiafacil.com/horizonte", "directory"),
            ("https://generic.example/empresas/horizonte", "directory"),
            ("https://generic.example/horizonte", "directory", "Guia de empresas - Horizonte"),
            ("https://barbeariahorizonte.example/site/unidade", "web", NAME),
            ("https://catalogo.example/site/barbearia", "directory"),
            (SITE, "web"),
            ("javascript:alert(1)", "directory"),
        ]
        for item in cases:
            url, expected, *title = item
            with self.subTest(url=url):
                self.assertEqual(source_kind(url, title[0] if title else ""), expected)

    def test_priority_is_triage_not_a_site_or_identity_claim(self):
        cases = [
            (candidate(sources=[candidate()["sources"][0], {
                "url": "https://facebook.com/horizonte", "title": NAME, "snippet": "Osasco - SP", "source": "facebook", "access": "read",
            }]), "high"),
            (candidate(), "medium"),
            (candidate(website_candidates=[SITE]), "medium"),
            (owned_candidate(), "low"),
            (candidate(website_check_complete=False), "low"),
            (candidate(facts=[]), "low"),
        ]
        for record, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(confidence_priority(record, CITY)["priority"], expected)

    def listing(self, name="Espaço Vintage", **changes):
        row = {"url": "https://www.solutudo.com.br/empresas/sp/osasco/espaco-vintage", "source": "web", "access": "read",
               "title": "Espaço Vintage Barbearia em Osasco, SP | Barbearias | Solutudo", "snippet": "",
               "page_identity_facts": {"name": name, "city": "Osasco", "address": "Avenida General Pedro Pinho, Nº 832 - Pestana"}}
        row.update(changes)
        return {"name": name, "city": CITY, "sources": [row], "facts": []}

    def test_read_listing_supports_identity_of_a_business_without_site(self):
        result = identity_assessment(self.listing(), CITY)
        self.assertEqual((result["status"], result["confidence"]), ("supported", "medium"))

    def test_listing_needs_a_distinctive_name_or_a_second_site(self):
        single = self.listing("Sr Morais barbearia", title="Barbearia Morais em Osasco, SP | Solutudo")
        self.assertEqual(identity_assessment(single, CITY)["status"], "insufficient")
        other = {"url": "https://sites.appbarber.com.br/srmorais", "source": "web", "access": "indexed",
                 "title": "Sr.Morais barbearia - Barbearia em Osasco/SP", "snippet": "Av. General Pedro Pinho, 832"}
        single["sources"].append(other)
        single["facts"].append({"field": "address", "value": "Av. General Pedro Pinho, 832", "source": other["url"]})
        self.assertEqual(identity_assessment(single, CITY)["status"], "supported")

    def test_listings_with_different_addresses_are_ambiguous(self):
        record = self.listing()
        record["sources"].append({**record["sources"][0], "url": "https://www.guiamais.com.br/espaco-vintage",
                                  "page_identity_facts": {"name": "Espaço Vintage", "city": "Osasco", "address": "Rua da Estação, 55"}})
        self.assertEqual(identity_assessment(record, CITY)["status"], "ambiguous")

    def test_listing_page_that_does_not_name_the_business_is_ignored(self):
        for title in ("Página consultada: Espaço Vintage", "Barbearias em Osasco | Solutudo"):
            with self.subTest(title=title):
                self.assertEqual(identity_assessment(self.listing(title=title), CITY)["status"], "insufficient")


if __name__ == "__main__":
    unittest.main()
