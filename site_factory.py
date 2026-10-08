"""Deterministic, fact-grounded HTML for generated barber previews and sites."""

from __future__ import annotations

import html
import re
from collections import defaultdict
from collections.abc import Mapping


_SINGLE_VALUE_FIELDS = ("name", "address", "hours", "phone")
_LAYOUTS = {"classic", "editorial", "minimal"}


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


_LAYOUT_CSS = {
    "classic": """
      :root{--ink:#202821;--muted:#657168;--paper:#f3f0e8;--accent:#a77b49;--panel:#e6e1d5}
      body{background:var(--paper);color:var(--ink);font-family:Arial,sans-serif}
      .shell{max-width:1180px;margin:auto;padding:0 6vw}
      .topbar{display:flex;justify-content:space-between;align-items:center;padding:28px 0;border-bottom:1px solid #d4d0c6}
      .brand{font:600 20px Georgia,serif}.hero{padding:74px 0 66px;display:grid;grid-template-columns:1.25fr .75fr;gap:9%;align-items:center}
      h1{font:400 clamp(48px,7vw,88px)/.98 Georgia,serif;letter-spacing:-.045em;margin:18px 0 28px;max-width:780px}
      .hero-mark{min-height:300px;border-radius:180px 180px 12px 12px;background:linear-gradient(145deg,#27372d,#64705a);display:grid;place-items:center;color:#f3f0e8;font:italic 96px Georgia,serif}
      .services{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:18px}
      .service{background:#fffdf8;padding:24px;border-top:3px solid var(--accent)}
      .visit{background:var(--panel);padding:32px;display:grid;grid-template-columns:1fr 1fr;gap:24px}
    """,
    "editorial": """
      :root{--ink:#28221e;--muted:#776b60;--paper:#e9e2d6;--accent:#9d4e32;--panel:#d9cdbb}
      body{background:var(--paper);color:var(--ink);font-family:Georgia,serif}
      .shell{max-width:1320px;margin:auto;padding:0 7vw}
      .topbar{display:flex;justify-content:space-between;align-items:center;padding:20px 0;border-top:5px solid var(--ink);border-bottom:1px solid var(--ink)}
      .brand{font:700 17px Arial,sans-serif;letter-spacing:.11em;text-transform:uppercase}.hero{padding:62px 0 80px;position:relative}
      h1{font:400 clamp(60px,11vw,150px)/.82 Georgia,serif;letter-spacing:-.07em;margin:22px 0 30px;max-width:1100px}
      .hero-mark{position:absolute;right:8%;top:55px;border:1px solid var(--accent);color:var(--accent);width:100px;height:100px;border-radius:50%;display:grid;place-items:center;font:italic 54px Georgia,serif;transform:rotate(-12deg)}
      .services{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));border-top:1px solid var(--ink);border-left:1px solid var(--ink)}
      .service{padding:24px;min-height:135px;border-right:1px solid var(--ink);border-bottom:1px solid var(--ink)}
      .visit{padding:38px 0;border-top:4px solid var(--ink);border-bottom:1px solid var(--ink);display:grid;grid-template-columns:1fr 1fr;gap:24px}
    """,
    "minimal": """
      :root{--ink:#202124;--muted:#666b70;--paper:#fff;--accent:#315b50;--panel:#f2f4f3}
      body{background:var(--paper);color:var(--ink);font-family:Arial,sans-serif}
      .shell{max-width:900px;margin:auto;padding:0 7vw}
      .topbar{display:flex;justify-content:space-between;align-items:center;padding:25px 0;border-bottom:1px solid #e3e5e4}
      .brand{font-weight:700}.hero{padding:76px 0 70px;max-width:700px}
      h1{font:600 clamp(42px,7vw,76px)/1.02 Arial,sans-serif;letter-spacing:-.055em;margin:18px 0 24px}
      .hero-mark{display:none}
      .services{display:grid;grid-template-columns:1fr;border-top:1px solid #dfe2e0}
      .service{padding:20px 0;border-bottom:1px solid #dfe2e0}
      .visit{background:var(--panel);padding:28px;margin-top:56px;display:grid;grid-template-columns:1fr 1fr;gap:24px}
    """,
}


def render_site(lead: Mapping[str, object], final: bool = False) -> str:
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
    banner_html = f'<aside class="notice">{_text(banner)}</aside>' if banner else ""

    phone_html = ""
    if phones:
        phone = phones[0]
        dial = re.sub(r"[^\d+]", "", phone)
        if dial:
            phone_html = f'<p><a href="tel:{_text(dial)}">{_text(phone)}</a></p>'
    hours_html = f"<p>{' · '.join(_text(value) for value in hours)}</p>" if hours else ""
    service_html = "".join(
        f'<article class="service"><h3>{_text(service)}</h3></article>'
        for service in services
    )
    safe_layout = _text(layout)
    styles = _LAYOUT_CSS[layout]
    return f'''<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="{robots}">
<meta name="description" content="{safe_description}">
<meta name="referrer" content="no-referrer"><link rel="icon" href="data:,">
<title>{safe_title}</title><style>
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;line-height:1.55}}
{styles}
.notice{{padding:12px 18px;background:#202821;color:#fff;text-align:center;font:700 12px/1.4 Arial,sans-serif;letter-spacing:.04em}}
.topbar a,.service a{{color:inherit}}.topbar a{{font:600 13px Arial,sans-serif;text-decoration:none}}
.eyebrow{{font:700 11px/1.4 Arial,sans-serif;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}}
.intro{{color:var(--muted);font-size:18px;max-width:570px}}
.section{{padding:38px 0 54px}}.section-heading{{font:400 32px/1.1 Georgia,serif;margin:10px 0 26px}}
.service h3{{font-size:20px;margin:0}}.visit h2{{font:400 27px/1.15 Georgia,serif;margin:4px 0 12px}}
.visit p{{margin:8px 0}}.visit a{{color:var(--accent)}}footer{{padding:26px 0 38px;color:var(--muted);font:12px Arial,sans-serif;border-top:1px solid #d8dbd9}}
a:focus-visible{{outline:3px solid var(--accent);outline-offset:4px}}
@media(max-width:650px){{.shell{{padding-left:6vw;padding-right:6vw}}.topbar{{gap:16px}}.brand{{font-size:15px}}.hero{{padding:54px 0;display:block}}.hero-mark{{display:none}}.visit{{grid-template-columns:1fr}}.editorial .services{{grid-template-columns:1fr}}}}
@media(prefers-reduced-motion:reduce){{html{{scroll-behavior:auto}}}}
</style></head><body class="{safe_layout} layout-{safe_layout}">
{banner_html}<div class="shell"><nav class="topbar"><strong class="brand">{safe_name}</strong><a href="#servicos">Serviços ↗</a></nav>
<main class="hero"><p class="eyebrow">Barbearia</p><h1>{safe_name}</h1>
<p class="intro">Conheça os serviços disponíveis e encontre o endereço.</p>
<div class="hero-mark" aria-hidden="true">{_text(name[0])}</div></main>
<section class="section" id="servicos"><p class="eyebrow">Serviços</p><h2 class="section-heading">Serviços confirmados</h2><div class="services">{service_html}</div></section>
<section class="visit" id="visite"><div><p class="eyebrow">Endereço</p><h2>Como encontrar</h2><p>{safe_address}</p></div>
<div>{f'<h2>Informações</h2>{hours_html}{phone_html}' if hours_html or phone_html else ''}</div></section>
<footer><strong>{safe_name}</strong></footer></div></body></html>'''
