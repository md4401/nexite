"""Conservative identity and website triage for public research results."""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from urllib.parse import urlsplit


_GENERIC = {
    "barbearia", "barbearias", "barber", "barbershop", "shop", "de", "do", "da",
    "em", "osasco", "sp", "sao", "paulo", "unidade", "oficial", "site", "home", "ltda", "eireli", "mei", "epp",
    "pet", "pets", "petshop",
}
_ADDRESS_WORDS = {"rua", "r", "avenida", "av", "alameda", "travessa", "estrada", "rodovia"}
_BOOKING = ("booksy.com", "appbarber.com.br", "fresha.com", "trinks.com")
_SOCIAL = ("instagram.com", "facebook.com", "fb.com", "fb.me", "youtube.com", "tiktok.com",
           "linkedin.com", "pinterest.com", "x.com", "twitter.com")
_HUBS = ("linktr.ee", "wa.me", "whatsapp.com", "beacons.ai", "bio.site")
_LISTINGS = (
    "solutudo.com.br",
    "cylex.com.br", "locaisdobrasil.com.br", "starofservice.com.br", "osascofacil.com.br",
    "buscacidade.com.br", "google.com", "google.com.br", "bing.com", "yelp.com", "yahoo.com", "duckduckgo.com",
    "guiamais.com.br", "guiafacil.com", "todosnegocios.com",
)
_DIRECTORIES = (*_LISTINGS, *_SOCIAL, *_HUBS, *_BOOKING)
_SITE_KINDS = {"identity_match", "official_link", "domain_match"}


def _normalize(value: object) -> str:
    text = "".join(c for c in unicodedata.normalize("NFKD", str(value or "")).casefold()
                   if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _tokens(value: object) -> set[str]:
    return {token for token in _normalize(value).split() if len(token) > 2 and token not in _GENERIC}


def _city_key(value: object) -> str:
    words = _normalize(value).split()
    if len(words) > 1 and words[-1] == "sp":
        words.pop()
    if len(words) > 2 and words[-2:] == ["sao", "paulo"]:
        words = words[:-2]
    return " ".join(words)


def _has_city(value: object, city: object) -> bool:
    city_key = _city_key(city)
    return bool(city_key and city_key in _city_key(value))


def _host(value: object) -> str:
    try:
        parsed = urlsplit(str(value or ""))
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            return ""
        return parsed.hostname.lower().removeprefix("www.").rstrip(".")
    except ValueError:
        return ""


def _is_directory(host: str) -> bool:
    return any(host == suffix or host.endswith("." + suffix) for suffix in _DIRECTORIES)


def source_kind(url: str, title: str = "") -> str:
    """Classify known providers before treating a URL as a business site."""
    host = _host(url)
    if not host:
        return "directory"
    title_text = _normalize(title)
    if re.search(r"(?:^| )(booksy|appbarber|fresha|trinks|agendapro)(?: |$)", title_text):
        return "booking"
    if re.search(r"(?:^| )(instagram|facebook|youtube|tiktok|linkedin)(?: |$)", title_text):
        return "social"
    if re.search(r"(?:^| )(linktree|linktr ee|beacons|bio site|link na bio)(?: |$)", title_text):
        return "hub"
    if re.search(r"(?:^| )(google maps|guia|catalogo|diretorio|lista de|solutudo|cylex|yelp|resultados de busca)(?: |$)", title_text):
        return "directory"
    if any(host == item or host.endswith("." + item) for item in _SOCIAL):
        return "social"
    if any(host == item or host.endswith("." + item) for item in _BOOKING):
        return "booking"
    if any(host == item or host.endswith("." + item) for item in _HUBS):
        return "hub"
    if not _is_directory(host) and _domain_matches(title, url):
        return "web"
    path = urlsplit(url).path.lower()
    # Guides outside the known list still look like guides: the word in the host, or an entry number ending the address.
    if re.search(r"guia|lista|catalogo|encontr|apontador|empresas|cnpj|negocios|classificados", host) or re.search(r"-\d{4,}/?$", path):
        return "directory"
    if (_is_directory(host) or host.startswith(("maps.", "search.")) or "/maps/" in path
            or re.search(r"/(?:empresas?|negocios?|estabelecimentos?|diretorios?|profiles?|profile|site)/", path)):
        return "directory"
    return "web"


def _domain_matches(name: object, url: object) -> bool:
    host = _normalize(_host(url)).replace(" ", "")
    tokens = _tokens(name)
    return bool(host and tokens and sum(token in host for token in tokens) / len(tokens) >= 0.66)


def _facts(record: dict, field: str) -> list[dict]:
    rows = record.get("facts")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and row.get("field") == field
            and str(row.get("value") or "").strip()]


def _values(record: dict, field: str) -> list[str]:
    values = [str(row.get("value", "")).strip() for row in _facts(record, field)]
    direct = record.get(field)
    if isinstance(direct, str) and direct.strip():
        values.insert(0, direct.strip())
    return list(dict.fromkeys(values))


def _address_key(value: object, city: object) -> str:
    words = _normalize(value).split()
    city_words = _city_key(city).split()
    if city_words:
        for start in range(len(words) - len(city_words) + 1):
            if words[start:start + len(city_words)] == city_words:
                del words[start:start + len(city_words)]
                break
    if len(words) > 1 and words[-1] == "sp":
        words.pop()
    if words and words[0] in _ADDRESS_WORDS:
        words[0] = {"r": "rua", "av": "avenida"}.get(words[0], words[0])
    return " ".join(words)


# Titles in street names are written in full or abbreviated depending on the source; each spelling maps to one form.
# A dropped title is not assumed: "Rua Padre João" and "Rua João" can be two streets.
_STREET_TITLES = {spelling: forms[0] for forms in (
    ("prof", "profa", "professor", "professora"), ("dr", "dra", "doutor", "doutora"), ("gen", "general"), ("cel", "coronel"),
    ("cap", "capitao"), ("mal", "marechal"), ("eng", "engenheiro"), ("pres", "presidente"), ("sen", "senador"),
    ("dep", "deputado"), ("ver", "vereador"), ("pe", "padre")) for spelling in forms}


def _street_key(value: object) -> str:
    """Street name plus number, so the same address matches across differently formatted listings."""
    words = _normalize(value).split()
    if words and words[0] in _ADDRESS_WORDS:
        words = words[1:]
    words = [_STREET_TITLES.get(word, word) for word in words]
    for index, word in enumerate(words):
        if index and word.isdigit() and len(word) <= 5:
            street = [w for w in words[:index] if w not in ("n", "no", "numero")]
            return " ".join(street) + " #" + word if street else ""
    return ""


def _unit_key(value: object, city: object) -> str:
    """Where a business is: street, number and room. Wording, district and postcode vary between sources."""
    street = _street_key(value)
    if not street:
        return _address_key(value, city)
    room = re.search(r"\b(sala|loja|conjunto|conj|apto|apartamento|box|bloco|andar)\s+(\w+)", _normalize(value))
    return street + (" " + room[1] + " " + room[2] if room else "")


def _listing_identity(name: str, city: str, sources: list[dict], facts: list[dict], distrusted=()) -> dict | None:
    """Identity from directory or booking pages about this business, for places without a site of their own."""
    found: dict[str, dict] = {}
    for row in sources:
        if _first_party_source(name, row) or _host(row.get("url")) in distrusted:
            continue
        # The primary title segment must name this business; synthetic or list-page titles do not count.
        title = re.split(r"\s+[-–—|]\s+|\s*\|\s*", str(row.get("title") or ""))[0]
        if not _name_supported(name, title):
            continue
        read = row.get("access") == "read"
        page = row.get("page_identity_facts") if isinstance(row.get("page_identity_facts"), dict) else {}
        addresses = ([page.get("address")] if read else
                     [fact.get("value") for fact in facts if fact.get("source") == row.get("url")])
        context = " ".join(str(row.get(key) or "") for key in ("title", "snippet")) + " " + str(page.get("city") or "")
        for address in addresses:
            key = _street_key(address)
            if key and _has_city(str(address) + " " + context, city):
                entry = found.setdefault(key, {"hosts": set(), "read": False, "profile": False})
                entry["hosts"].add(_host(row.get("url")))
                entry["read"] = entry["read"] or read
                # A booking profile is kept by the business itself, unlike a directory entry.
                entry["profile"] = entry["profile"] or (read and source_kind(str(row.get("url") or "")) == "booking")
    if not found:
        return None
    if len(found) > 1:
        return {"status": "ambiguous", "reason": "Listagens públicas apresentam endereços diferentes; conferir a unidade.",
                "confidence": "low"}
    entry = next(iter(found.values()))
    # A single listing can be stale or belong to a namesake: require a distinctive name or a second site in agreement.
    if len(entry["hosts"]) >= 2 or entry["profile"] or (entry["read"] and len(_tokens(name)) >= 2):
        return {"status": "supported", "reason": "Nome, cidade e endereço completo conferem em listagem pública; conferir a unidade.",
                "confidence": "medium"}
    return None


def _phone_key(value: object) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    return digits[2:] if digits.startswith("55") and len(digits) in (12, 13) else digits


def identity_match(candidate: dict, lead: dict, city: str) -> str:
    """Conservatively decide whether a result belongs to an existing lead."""
    if not isinstance(candidate, dict) or not isinstance(lead, dict):
        return "ambiguous"
    expected_city = _city_key(city)
    candidate_city = _city_key(candidate.get("city") or city)
    lead_city = _city_key(lead.get("city"))
    if not expected_city or not lead_city:
        return "ambiguous"
    if lead_city != expected_city or candidate_city != expected_city:
        return "different"

    # The registry number settles it when both records carry one; otherwise compare what is published.
    numbers = [_registry_number(record) for record in (candidate, lead)]
    if all(numbers):
        return "same" if numbers[0] == numbers[1] else "different"

    candidate_name, lead_name = _normalize(candidate.get("name")), _normalize(lead.get("name"))
    if not candidate_name or not lead_name:
        return "ambiguous"
    if candidate_name != lead_name:
        overlap = _tokens(candidate_name) & _tokens(lead_name)
        if not overlap:
            return "different"

    candidate_discovery = candidate.get("discovery") if isinstance(candidate.get("discovery"), dict) else {}
    lead_discovery = lead.get("discovery") if isinstance(lead.get("discovery"), dict) else {}
    candidate_place = str(candidate.get("place_id") or candidate_discovery.get("place_id") or "").strip()
    lead_place = str(lead_discovery.get("place_id") or lead.get("place_id") or "").strip()
    if candidate_place and lead_place:
        if candidate_place != lead_place:
            return "different"
        return "same" if candidate_name == lead_name else "ambiguous"

    candidate_addresses = {_unit_key(value, city) for value in _values(candidate, "address")}
    lead_addresses = {_unit_key(value, city) for value in _values(lead, "address")}
    candidate_addresses.discard("")
    lead_addresses.discard("")
    if len(candidate_addresses) > 1 or len(lead_addresses) > 1:
        return "ambiguous"
    if candidate_addresses and lead_addresses:
        candidate_address, lead_address = next(iter(candidate_addresses)), next(iter(lead_addresses))
        if candidate_address == lead_address:
            if candidate_name != lead_name:
                return "ambiguous"
            candidate_phones = {_phone_key(value) for value in _values(candidate, "phone")} - {""}
            lead_phones = {_phone_key(value) for value in _values(lead, "phone")} - {""}
            if len(candidate_phones) > 1 or len(lead_phones) > 1:
                return "ambiguous"
            if candidate_phones and lead_phones and candidate_phones != lead_phones:
                return "ambiguous"
            return "same"
        if any(char.isdigit() for char in candidate_address) and any(char.isdigit() for char in lead_address):
            return "different"
    return "ambiguous"


def _registry_number(record: dict) -> str:
    registry = record.get("registry")
    if not isinstance(registry, dict):
        discovery = record.get("discovery")
        registry = discovery.get("registry") if isinstance(discovery, dict) else None
    return str(registry.get("cnpj") or "") if isinstance(registry, dict) else ""


def same_business(first: dict, second: dict, city: str) -> bool:
    """Merge search results that are one business under two spellings: a shared phone and a shared name word."""
    relation = identity_match(first, second, city)
    if relation == "same":
        return True
    if relation == "different":
        return False
    phones = [{_phone_key(value) for value in _values(record, "phone")} - {""} for record in (first, second)]
    return bool(phones[0] & phones[1] and _tokens(first.get("name")) & _tokens(second.get("name")))


def _source_rows(candidate: dict) -> list[dict]:
    sources = candidate.get("sources")
    return [source for source in sources if isinstance(source, dict)] if isinstance(sources, list) else []


def _name_supported(name: str, value: object) -> bool:
    wanted, found = _tokens(name), _tokens(value)
    return bool(wanted and found and len(wanted & found) / len(wanted) >= 0.75
                and len(wanted & found) / len(found) >= 0.75)


def _first_party_source(name: str, source: dict) -> bool:
    url = source.get("url")
    host = _host(url)
    kind = source_kind(str(url or ""), str(source.get("title") or ""))
    if not host or kind not in ("web", "social"):
        return False
    if kind == "web":
        return _domain_matches(name, url)
    # A named profile handle is useful, but a read page can establish the brand directly.
    try:
        path = re.sub(r"[^a-z0-9]", "", _normalize(urlsplit(str(url)).path))
    except ValueError:
        return False
    tokens = _tokens(name)
    handle_matches = bool(tokens and all(token in path for token in tokens))
    page_identity = source.get("page_identity_facts")
    page_identity = page_identity if isinstance(page_identity, dict) else {}
    read_page_matches = (source.get("access") == "read" and _name_supported(name, page_identity.get("name"))
                         and bool(str(page_identity.get("address") or "").strip()))
    return handle_matches or read_page_matches


def identity_assessment(candidate: dict, city: str) -> dict:
    """Rate whether evidence supports the named business and pilot location."""
    candidate = candidate if isinstance(candidate, dict) else {}
    name = str(candidate.get("name") or "").strip()
    if not _tokens(name) or not _normalize(city):
        return {"status": "insufficient", "reason": "Nome ou cidade insuficiente para conferir a identidade.",
                "confidence": "low"}
    conflicts = candidate.get("identity_conflicts")
    if isinstance(conflicts, list) and conflicts:
        return {"status": "ambiguous", "reason": "As fontes apresentam divergências de identidade ou unidade.",
                "confidence": "low"}

    registry = candidate.get("registry") if isinstance(candidate.get("registry"), dict) else {}
    registered = str(registry.get("address") or "")
    if (registry.get("cnpj") and _name_supported(name, registry.get("name"))
            and _has_city(registered, city) and re.search(r"\d", registered)):
        return {"status": "supported", "reason": "Cadastro oficial (CNPJ ativo) informa este nome fantasia e endereço na cidade.",
                "confidence": "high"}

    facts = _facts(candidate, "address")
    sources = _source_rows(candidate)
    domains = set()
    primary_addresses = set()
    primary_phones = set()
    full_address_source = False
    for fact in facts:
        source_url = fact.get("source")
        source = next((row for row in sources if row.get("url") == source_url), {"url": source_url})
        if not _first_party_source(name, source):
            continue
        address = str(fact.get("value") or "")
        source_row = next((row for row in sources if row.get("url") == source_url), {})
        page_identity = source_row.get("page_identity_facts")
        page_identity = page_identity if isinstance(page_identity, dict) else {}
        city_present = any(_has_city(value, city) for value in (
            address, page_identity.get("city", ""), source_row.get("city", ""),
            source_row.get("title", ""), source_row.get("snippet", ""),
        ))
        if not city_present or not re.search(r"\d", address) or source_row.get("access") != "read":
            continue
        name_text = " ".join((str(source_row.get("title", "")), str(source_row.get("snippet", ""))))
        name_fact = any(_name_supported(name, row.get("value")) and row.get("source") == source_url
                        for row in _facts(candidate, "name"))
        page_name = str(page_identity.get("name") or "").strip()
        name_supported = (_name_supported(name, page_name) if page_name else
                          name_fact or _name_supported(name, name_text))
        if not name_supported:
            continue
        full_address_source = True
        address_key = _address_key(address, city)
        if address_key:
            primary_addresses.add(address_key)
        phone_values = [str(row.get("value") or "") for row in _facts(candidate, "phone")
                        if row.get("source") == source_url]
        phone_values.extend(page_identity.get("phone", []) if isinstance(page_identity.get("phone"), list)
                            else [page_identity.get("phone", "")])
        primary_phones.update(_phone_key(value) for value in phone_values if _phone_key(value))
        host = _host(source_url)
        if host:
            domains.add(host)
    # Page identity extraction can expose another branch even when fact suggestions
    # were deduplicated to only one address.
    for source_row in sources:
        if source_row.get("access") != "read" or not _first_party_source(name, source_row):
            continue
        page_identity = source_row.get("page_identity_facts")
        page_identity = page_identity if isinstance(page_identity, dict) else {}
        address = str(page_identity.get("address") or "")
        if not address or not re.search(r"\d", address):
            continue
        city_present = any(_has_city(value, city) for value in (
            address, page_identity.get("city", ""), source_row.get("city", ""),
            source_row.get("title", ""), source_row.get("snippet", ""),
        ))
        if not city_present:
            continue
        page_name = str(page_identity.get("name") or "").strip()
        if page_name and not _name_supported(name, page_name):
            continue
        if not page_name and not _name_supported(name, source_row.get("title", "")):
            continue
        primary_addresses.add(_address_key(address, city))
        phone_values = page_identity.get("phone", [])
        phone_values = phone_values if isinstance(phone_values, list) else [phone_values]
        primary_phones.update(_phone_key(value) for value in phone_values if _phone_key(value))
    for source in sources:
        source_text = str(source.get("title", "")) + " " + str(source.get("snippet", ""))
        page_identity = source.get("page_identity_facts")
        page_identity = page_identity if isinstance(page_identity, dict) else {}
        city_present = any(_has_city(value, city) for value in (
            source_text, page_identity.get("city", ""), source.get("city", ""),
        ))
        if (source.get("access") == "read" and _first_party_source(name, source)
                and _name_supported(name, source.get("title", "")) and city_present):
            host = _host(source.get("url"))
            if host:
                domains.add(host)
    if len(primary_addresses) > 1:
        return {"status": "ambiguous", "reason": "Fontes primárias apresentam endereços completos diferentes para a mesma unidade.",
                "confidence": "low"}
    if full_address_source:
        confidence = "high" if len(domains) > 1 and len(primary_phones) <= 1 else "medium"
        return {"status": "supported", "reason": "Nome, cidade e endereço completo conferem em fonte primária.",
                "confidence": confidence}
    listing = _listing_identity(name, city, sources, facts, set(candidate.get("distrusted_hosts") or ()))
    if listing:
        return listing
    return {"status": "insufficient", "reason": "Falta uma fonte primária que confirme nome, cidade e endereço completo.",
            "confidence": "low"}


def _valid_site_evidence(candidate: dict, item: dict, name: str, city: str, identity: dict) -> bool:
    # The domain registrar naming the same company number is proof on its own.
    if item.get("confirmed") is True and item.get("kind") == "registrant_match":
        return bool(_host(item.get("url")) and _registry_number(candidate))
    # Domain similarity and an official-link label are leads for review, not proof.
    if item.get("confirmed") is not True or item.get("kind") != "identity_match":
        return False
    url, source = item.get("url"), item.get("source")
    target_host, source_host = _host(url), _host(source)
    if not (target_host and source_host and target_host == source_host and not _is_directory(target_host)
            and _domain_matches(name, url) and identity.get("status") == "supported"):
        return False
    page = next((row for row in _source_rows(candidate)
                 if row.get("url") == source and row.get("access") == "read"
                 and _first_party_source(name, row)), None)
    if not page:
        return False
    page_identity = page.get("page_identity_facts")
    page_identity = page_identity if isinstance(page_identity, dict) else {}
    page_address = str(page_identity.get("address") or "")
    page_name = page_identity.get("name")
    page_city = page_identity.get("city") or page.get("city") or page.get("title", "") + " " + page.get("snippet", "")
    return bool(_name_supported(name, page_name) and re.search(r"\d", page_address)
                and _has_city(page_city, city))


def _site_checks_complete(candidate: dict) -> bool:
    if candidate.get("website_check_complete") is not True:
        return False
    checks = candidate.get("site_checks")
    if not isinstance(checks, list) or not checks:
        return False
    checks = [item for item in checks if isinstance(item, dict) and item.get("purpose") == "site"]
    return bool(checks) and all(item.get("status") == "completed" and not item.get("warning") for item in checks)


def site_assessment(candidate: dict, city: str) -> dict:
    """Classify website evidence without treating arbitrary search hits as owned sites."""
    candidate = candidate if isinstance(candidate, dict) else {}
    name = str(candidate.get("name") or "")
    identity = identity_assessment(candidate, city)
    evidence = candidate.get("website_evidence")
    evidence = [item for item in evidence if isinstance(item, dict)] if isinstance(evidence, list) else []
    confirmed = [item for item in evidence if _valid_site_evidence(candidate, item, name, city, identity)]
    if confirmed:
        return {"status": "with_site", "reason": "Uma fonte primária confirma o vínculo com um site próprio.",
                "evidence": confirmed}

    possible = []
    for item in evidence:
        if item.get("kind") in _SITE_KINDS and _host(item.get("url")) and not _is_directory(_host(item.get("url"))):
            possible.append(item)
    urls = candidate.get("website_candidates")
    if isinstance(urls, list):
        for url in urls:
            host = _host(url)
            if host and not _is_directory(host) and _domain_matches(name, url):
                possible.append({"url": url, "kind": "domain_match", "confirmed": False})
    for source in _source_rows(candidate):
        page_identity = source.get("page_identity_facts")
        page_identity = page_identity if isinstance(page_identity, dict) else {}
        # A different domain name can still host this business; keep a read identity match for review.
        read_match = (source.get("access") == "read" and _name_supported(name, page_identity.get("name"))
                      and _has_city(page_identity.get("city"), city)
                      and bool(re.search(r"\d", str(page_identity.get("address") or ""))))
        if (source_kind(str(source.get("url") or ""), str(source.get("title") or "")) == "web"
                and (_first_party_source(name, source) or read_match)):
            possible.append({"url": source.get("url"), "kind": "identity_match" if read_match else "domain_match", "confirmed": False,
                             "source": source.get("url")})
    details = candidate.get("details")
    if isinstance(details, list):
        for detail in details:
            if isinstance(detail, dict) and detail.get("kind") == "website":
                url = detail.get("value")
                if _domain_matches(name, url) and not _is_directory(_host(url)):
                    possible.append({"url": url, "kind": "official_link", "confirmed": False,
                                     "source": detail.get("source")})
    # A link to a domain that does not exist (some platforms publish made-up addresses) is not a site.
    dead = set(candidate.get("dead_hosts") or ())
    possible = [item for item in possible if _host(item.get("url")) not in dead]
    # The registry of .br domains answers by company number, whatever name the site uses.
    owned = candidate.get("registrant_domains") if _registry_number(candidate) else None
    if not possible and isinstance(owned, int) and owned > 0:
        return {"status": "possible_site", "evidence": [],
                "reason": f"O CNPJ é titular de {owned} domínio(s) .br; conferir se algum é o site do negócio."}
    if possible:
        unique = {}
        for item in possible:
            unique.setdefault(str(item.get("url") or ""), item)
        return {"status": "possible_site", "reason": "Há um possível vínculo com site próprio que precisa de conferência.",
                "evidence": list(unique.values())}
    if _site_checks_complete(candidate):
        probed = candidate.get("domain_checks")
        probed = len([item for item in probed if isinstance(item, dict) and item.get("status") != "unavailable"]) if isinstance(probed, list) else 0
        return {"status": "no_site_found", "reason": "As verificações de site foram concluídas sem vínculo próprio identificado"
                + (f"; {probed} endereços prováveis conferidos." if probed else ".")
                + (" O CNPJ não é titular de nenhum domínio .br." if owned == 0 else ""), "evidence": []}
    return {"status": "unresolved", "reason": "As verificações de site estão ausentes, incompletas ou falharam.",
            "evidence": []}


def commercial_signals(candidate: dict, year: int | None = None) -> dict:
    """Public signs that the business is established and already spends on its presence. Not a payment estimate."""
    score, reasons = 0, []
    since = str((candidate.get("registry") or {}).get("since") or "")[:4]
    years = (year or datetime.now().year) - int(since) if since.isdigit() else 0
    if years >= 3:
        score += 25; reasons.append(f"{years} anos de CNPJ ativo")
    kinds = {source_kind(str(row.get("url") or ""), str(row.get("title") or "")) for row in _source_rows(candidate)}
    if "booking" in kinds:
        score += 25; reasons.append("usa plataforma de agendamento")
    if "social" in kinds:
        score += 15; reasons.append("tem perfil social")
    followers = (candidate.get("instagram") or {}).get("followers") or 0
    if followers >= 1000:
        score += 20; reasons.append(f"{followers} seguidores")
    if _facts(candidate, "phone"):
        score += 15; reasons.append("telefone público")
    details = candidate.get("details") if isinstance(candidate.get("details"), list) else []
    rating = next((str(item.get("value")) for item in details if isinstance(item, dict) and item.get("kind") == "rating"), "")
    reviews = re.search(r"em (\d+) avalia", rating)
    if reviews and int(reviews[1]) >= 30:
        score += 20; reasons.append("nota " + rating)
    return {"score": min(score, 100), "reasons": reasons}


def confidence_priority(candidate: dict, city: str) -> dict:
    identity = identity_assessment(candidate, city)
    site = site_assessment(candidate, city)
    site_confidence = {"with_site": "high", "no_site_found": "high", "possible_site": "medium",
                       "unresolved": "low"}[site["status"]]
    if identity["status"] == "supported" and site["status"] == "no_site_found":
        priority = "high" if identity["confidence"] == "high" else "medium"
        next_action = "Conferir manualmente a unidade e as informações antes de abordar."
    elif identity["status"] == "supported" and site["status"] == "possible_site":
        priority = "medium"
        next_action = "Conferir se o possível site pertence a esta unidade."
    elif site["status"] == "with_site":
        priority = "low"
        next_action = "Revisar o vínculo confirmado; não incluir como comércio sem site."
    else:
        priority = "low"
        next_action = "Buscar evidência primária ou concluir a checagem de site."
    return {"identity_confidence": identity["confidence"], "site_confidence": site_confidence,
            "priority": priority, "reason": identity["reason"] + " " + site["reason"],
            "next_action": next_action}
