"""Deterministic, fact-grounded HTML for generated business previews and sites."""

from __future__ import annotations

import html
import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping
from urllib.parse import quote_plus, urlparse

from brand_assets import normalize_visual, readable_accent, selected_assets
from site_templates import BASE_CSS, FALLBACK, MOBILE_CSS, SEGMENTS, TEMPLATE_CSS


_SINGLE_VALUE_FIELDS = ("name", "address", "hours", "phone")
_LAYOUTS = {"classic", "editorial", "minimal"}
LINK_FIELDS = ("phone", "booking", "whatsapp", "email", "instagram", "facebook")
_LINK_HOSTS = {"whatsapp": ("wa.me", "whatsapp.com"), "instagram": ("instagram.com",), "facebook": ("facebook.com",)}
_EMAIL = re.compile(r"[A-Za-z0-9.!#$%&*+/_=?^-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+\Z")
_EXTERNAL = ' target="_blank" rel="noopener noreferrer"'


def _text(value: object) -> str:
    return html.escape(str(value), quote=True)


def _normalized(value: str) -> str:
    return " ".join(value.split()).casefold()


def _confirmed_facts(lead: Mapping[str, object]) -> dict[str, list[str]]:
    collected: dict[str, list[str]] = defaultdict(list)
    raw_facts = lead.get("facts", ())
    if not isinstance(raw_facts, (list, tuple)):
        raise ValueError("Fatos confirmados inválidos.")
    for fact in raw_facts:
        if not isinstance(fact, Mapping) or fact.get("verified") is not True:
            continue
        field = fact.get("field")
        value = fact.get("value")
        if isinstance(field, str) and isinstance(value, str) and value.strip():
            collected[field].append(value.strip())

    for field in _SINGLE_VALUE_FIELDS:
        variants = {_normalized(value) for value in collected.get(field, [])}
        if len(variants) > 1:
            raise ValueError(f"Há fatos confirmados conflitantes para {field}.")

    for field in ("name", "address", "services"):
        if not collected.get(field):
            raise ValueError(f"Falta confirmar {field}.")

    business_name = collected["name"][0]
    lead_name = lead.get("name")
    if isinstance(lead_name, str) and lead_name.strip() and _normalized(lead_name) != _normalized(business_name):
        raise ValueError("O nome confirmado diverge do nome do negócio.")
    return collected


def _segment(value: object) -> str:
    """Template family for what the operator typed: "Pet shops" and "Clínica veterinária" are both petshop."""
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode().casefold()
    return next((key for key, spec in SEGMENTS.items() if re.search(spec["match"], text)), "")


def fact_link(field: str, value: str) -> tuple[str, str]:
    """Safe (href, label) for a contact fact, so nothing typed or scraped becomes an arbitrary link."""
    value = value.strip()
    if field == "phone":
        digits = re.sub(r"\D", "", value)
        national = digits[2:] if len(digits) in (12, 13) and digits.startswith("55") else digits
        if not re.fullmatch(r"[1-9][0-9]{9,10}", national):
            raise ValueError("Telefone inválido; informe o número brasileiro com DDD.")
        return "tel:" + ("+" if value.startswith("+") else "") + digits, value
    if field == "email":
        local = value.split("@", 1)[0]
        if not _EMAIL.match(value) or local.startswith(".") or local.endswith(".") or ".." in local:
            raise ValueError("E-mail inválido.")
        return "mailto:" + value, value
    if field == "whatsapp" and not value.lower().startswith("http"):
        digits = re.sub(r"\D", "", value)
        if not 10 <= len(digits) <= 13:
            raise ValueError("WhatsApp inválido; informe o número com DDD ou o link wa.me.")
        return "https://wa.me/" + (digits if len(digits) > 11 else "55" + digits), value
    if field == "instagram" and re.fullmatch(r"@?[A-Za-z0-9._]{1,30}", value):
        value = "https://www.instagram.com/" + value.lstrip("@") + "/"
    parsed = urlparse(value)
    host = (parsed.hostname or "").removeprefix("www.")
    allowed = _LINK_HOSTS.get(field)
    if (parsed.scheme != "https" or not host or parsed.username or parsed.password
            or any(ord(char) < 33 for char in value)
            or allowed and not any(host == name or host.endswith("." + name) for name in allowed)):
        raise ValueError(f"Link de {field} inválido; use o endereço https do perfil ou da página.")
    handle = parsed.path.strip("/").split("/")[0]
    labels = {"whatsapp": "Abrir conversa", "instagram": "@" + handle if handle else "Instagram", "facebook": "Facebook"}
    return value, labels.get(field, host)


def _anchor(link: tuple[str, str], classes: str = "") -> str:
    href, label = link
    attribute = f' class="{classes}"' if classes else ""
    return f'<a{attribute} href="{_text(href)}"{_EXTERNAL if href.startswith("https://") else ""}>{_text(label)}</a>'


def _asset_url(asset: Mapping[str, object], urls: Mapping[str, str] | None) -> str:
    value = urls.get(asset["id"]) if isinstance(urls, Mapping) else None
    if not isinstance(value, str) or not value or any(ord(char) < 32 for char in value):
        raise ValueError("Falta URL segura para imagem selecionada.")
    if not (value.startswith("/") and not value.startswith("//") or value.startswith("assets/") or value.startswith("https://")) or "\\" in value:
        raise ValueError("URL de imagem selecionada inválida.")
    return _text(value)


def _image(asset: Mapping[str, object], url: str, *, cover: bool = False) -> str:
    loading = ' fetchpriority="high"' if cover else ' loading="lazy"'
    return (f'<img src="{url}" alt="{_text(asset["alt"])}" '
            f'width="{asset["width"]}" height="{asset["height"]}" '
            f'decoding="async"{loading}>')


def render_site(lead: Mapping[str, object], final: bool = False,
                asset_urls: Mapping[str, str] | None = None, claim_url: str = "") -> str:
    """Render a safe standalone site from confirmed facts in a lead mapping.

    Preview output is always marked and excluded from indexing. Final output is
    available only for a non-demo lead whose approval matches content_version.
    """
    if not isinstance(lead, Mapping):
        raise ValueError("O negócio informado é inválido.")
    demo = lead.get("demo") is True
    if final:
        if demo:
            raise ValueError("Um negócio fictício não pode gerar site final.")
        version = lead.get("content_version")
        approval = lead.get("approval")
        if version is None or not isinstance(approval, Mapping) or approval.get("content_version") != version:
            raise ValueError("A versão atual precisa de aprovação antes da entrega.")

    facts = _confirmed_facts(lead)
    name = facts["name"][0]
    address = facts["address"][0]
    services = list({_normalized(service): service for service in reversed(facts["services"])}.values())[::-1]
    hours = facts.get("hours", [])
    phones = facts.get("phone", [])
    layout = lead.get("layout", "classic")
    if not isinstance(layout, str) or layout not in _LAYOUTS:
        raise ValueError("Layout inválido; use classic, editorial ou minimal.")

    visual = normalize_visual(lead.get("visual"))
    selected = selected_assets(visual)
    resolved = {
        asset["id"]: _asset_url(asset, asset_urls)
        for asset in [selected["logo"], selected["cover"], *selected["gallery"]] if asset
    }
    palette = visual.get("palette")
    palette_css = ""
    if palette and palette["confirmed"]:
        accent_ink = readable_accent(palette["accent"], (palette["background"], palette["panel"]))
        palette_css = (":root{" +
                       f'--ink:{palette["text"]};--muted:{palette["text"]};'
                       f'--paper:{palette["background"]};--accent:{accent_ink};'
                       f'--panel:{palette["panel"]}' + "}")

    safe_name = _text(name)
    safe_address = _text(address)
    safe_title = f"{safe_name} | Serviços e endereço"
    safe_description = _text(f"{name}: {', '.join(services)}. Endereço: {address}.")
    robots = "index,follow" if final else "noindex,nofollow,noarchive"
    if demo:
        banner = "EXEMPLO FICTÍCIO · Nenhum comércio real está representado."
    elif final:
        banner = ""
    else:
        banner = "DEMONSTRAÇÃO · Proposta de site. Publicação sujeita à aprovação do responsável."
    # On a live preview the owner can ask for the site right there; exported and final pages carry no such link.
    claim_html = (f' <a href="{_text(claim_url)}" style="display:inline-block;margin-left:8px;padding:4px 12px;border-radius:999px;'
                  f'background:#111;color:#fff;font-weight:700;text-decoration:none">Quero este site</a>') if claim_url and not demo and not final else ""
    banner_html = f'<aside class="notice">{_text(banner)}{claim_html}</aside>' if banner else ""

    segment = _segment(lead.get("segment"))
    copy = SEGMENTS.get(segment, FALLBACK)
    styles = TEMPLATE_CSS[(segment or "barbearia", layout)]
    services_label = _text(copy["services"])
    since = facts.get("since", [""])[0]
    since_fact = next((fact for fact in lead["facts"] if isinstance(fact, Mapping)
                       and fact.get("verified") is True and fact.get("field") == "since"), {})
    registry_date = "cnpj" in (str(since_fact.get("source", "")) + " " + str(since_fact.get("confidence", ""))).casefold()
    year_label = (f"CNPJ aberto em {since}" if registry_date else f"desde {since}") if since.isdigit() else since
    eyebrow = " · ".join(part for part in (copy["label"], year_label) if part)
    eyebrow_html = f'<p class="eyebrow">{_text(eyebrow[:1].upper() + eyebrow[1:])}</p>' if eyebrow else ""

    # Every further confirmed finding has its own place; a section with nothing confirmed is left out.
    links = {field: fact_link(field, facts[field][0]) for field in LINK_FIELDS if facts.get(field)}
    dial = links["phone"][0][4:] if "phone" in links else ""
    calls = [("Agendar", links["booking"][0])] if "booking" in links else []
    if "whatsapp" in links:
        calls.append(("WhatsApp", links["whatsapp"][0]))
    if dial:
        calls.append(("Ligar", "tel:" + dial))
    cta_html = "".join(_anchor((href, label), "btn hero-cta" if index == 0 else "btn alt hero-alt")
                       for index, (label, href) in enumerate(calls[:2]))
    # The same actions close the page, sit in the header on wide screens and stay within thumb reach on phones.
    closing_html = "".join(_anchor((href, label), "btn" if index == 0 else "btn alt") for index, (label, href) in enumerate(calls))
    top_cta_html = _anchor((calls[0][1], calls[0][0]), "btn top-cta") if calls else ""

    # A price that names a listed service sits beside it; any other priced item joins the list.
    priced, extra_items = {}, []
    listed = {_normalized(service) for service in services}
    for entry in facts.get("price", []):
        match = re.match(r"(.*?)[\s:–—-]*(R\$\s*\d.*)$", entry)
        label, amount = (match.group(1).strip(), match.group(2).strip()) if match else (entry, "")
        if _normalized(label) in listed:
            priced[_normalized(label)] = amount
        else:
            extra_items.append((label or amount, amount if label else ""))
    items = [(service, priced.get(_normalized(service), "")) for service in services] + extra_items
    service_html = "".join(
        f'<article class="service"><h3>{_text(label)}</h3>'
        + (f'<span class="price">{_text(amount)}</span>' if amount else "") + "</article>"
        for label, amount in items
    )

    about = facts.get("about", [""])[0]
    intro = about or copy["intro"]
    if len(intro) > 240:
        intro = intro[:240].rsplit(" ", 1)[0] + "…"
    about_html = (f'<section class="about-block" id="sobre"><div class="wrap block-in"><h2>Sobre</h2>'
                  f'<p class="about-text">{_text(about)}</p></div></section>') if about and about != intro else ""

    map_link = ("https://www.google.com/maps/search/?api=1&query=" + quote_plus(f"{name}, {address}"), "Ver no mapa")
    contact = [("Endereço", f'{safe_address}<br>{_anchor(map_link, "map-link")}')]
    if hours:
        contact.append(("Horário", "<br>".join(_text(value) for value in hours)))
    if dial:
        contact.append(("Telefone", _anchor(("tel:" + dial, phones[0]))))
    contact += [(title, _anchor((links[field][0], "Conversar pelo WhatsApp") if field == "whatsapp" else
                               (links[field][0], "Abrir agendamento") if field == "booking" else links[field])) for field, title in
                (("whatsapp", "WhatsApp"), ("email", "E-mail"), ("booking", "Agendamento")) if field in links]
    social = [_anchor(links[field]) for field in ("instagram", "facebook") if field in links]
    if social:
        contact.append(("Redes sociais", "<br>".join(social)))
    contact_html = "".join(f"<div><dt>{title}</dt><dd>{body}</dd></div>" for title, body in contact)

    # What a visitor checks first, right under the name: when it opens, where it is, what others say.
    quick = [("Horário", "<br>".join(_text(value) for value in hours))] if hours else []
    quick.append(("Endereço", f"{safe_address} {_anchor(map_link)}"))
    if facts.get("rating"):
        origin = next((str(fact.get("source") or "") for fact in lead["facts"]
                       if isinstance(fact, Mapping) and fact.get("verified") is True and fact.get("field") == "rating"), "")
        host = (urlparse(origin).hostname or "").removeprefix("www.") if origin.startswith("http") else ""
        quick.append(("Avaliação", _text(facts["rating"][0]) + (f"<small>Fonte: {_text(host)}</small>" if host else "")))
    quick_html = ('<section class="quick-block" aria-label="Informações rápidas"><div class="wrap"><dl class="quick">'
                  + "".join(f"<div><dt>{title}</dt><dd>{body}</dd></div>" for title, body in quick)
                  + "</dl></div></section>") if len(quick) > 1 else ""
    dock_html = "".join(_anchor((href, label)) for label, href in calls[:2] + [("Mapa", map_link[0])])
    safe_layout = _text(layout)
    logo_html = _image(selected["logo"], resolved[selected["logo"]["id"]]) if selected["logo"] else ""
    brand_html = f'{logo_html}<span>{safe_name}</span>'
    cover_html = (f'<div class="hero-visual">{_image(selected["cover"], resolved[selected["cover"]["id"]], cover=True)}</div>'
                  if selected["cover"] else "")
    gallery = [asset for asset in selected["gallery"] if not selected["cover"] or asset["id"] != selected["cover"]["id"]]
    gallery_html = (f'<section class="gallery-block" id="fotos" aria-label="Fotos"><div class="wrap block-in"><h2>Fotos</h2>'
                    f'<div class="gallery">{"".join(_image(asset, resolved[asset["id"]]) for asset in gallery)}</div></div></section>') if gallery else ""
    hero_class = "hero has-cover" if selected["cover"] else "hero no-cover"
    nav_html = "".join(f'<a href="#{target}">{label}</a>' for target, label, shown in (
        ("servicos", services_label, True), ("sobre", "Sobre", about_html),
        ("fotos", "Fotos", gallery_html), ("visite", "Contato", True)) if shown)
    return f'''<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="{robots}">
<meta name="description" content="{safe_description}">
<meta property="og:title" content="{safe_name}"><meta property="og:description" content="{safe_description}">
<meta property="og:type" content="website"><meta property="og:locale" content="pt_BR">
<meta name="referrer" content="no-referrer"><link rel="icon" href="data:,">
<title>{safe_title}</title><style>{BASE_CSS}{styles}{MOBILE_CSS}{palette_css}</style></head>
<body class="{safe_layout} layout-{safe_layout} segment-{segment or "geral"}">
<a class="skip-link" href="#conteudo">Pular para o conteúdo</a>
{banner_html}<div class="page"><header class="top"><div class="wrap top-in"><strong class="brand">{brand_html}</strong>
<nav aria-label="Seções">{nav_html}</nav>{top_cta_html}</div></header>
<main id="conteudo" tabindex="-1"><section class="{hero_class}"><div class="wrap hero-in"><div class="hero-copy">{eyebrow_html}<h1>{safe_name}</h1>
<p class="intro">{_text(intro)}</p><p class="actions">{cta_html}<a class="hero-link" href="#visite">Como chegar</a></p></div>
{cover_html}</div></section>
{quick_html}
<section class="services-block" id="servicos"><div class="wrap block-in"><h2>{services_label}</h2><div class="services">{service_html}</div></div></section>
{about_html}
{gallery_html}
<section class="visit-block" id="visite"><div class="wrap block-in"><div class="visit-lead"><h2>Contato</h2><p class="actions">{closing_html}</p></div>
<dl class="visit">{contact_html}</dl></div></section></main>
<footer><div class="wrap"><strong>{safe_name}</strong><span>{safe_address}</span></div></footer></div>
<nav class="dock" aria-label="Ações rápidas">{dock_html}</nav></body></html>'''
