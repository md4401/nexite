"""Visual templates for generated sites: three layouts for each business segment.

Every template styles the same markup from site_factory and reads only the five
colour tokens (--ink, --muted, --paper, --accent, --panel), so a confirmed brand
palette can replace them. Fonts are system stacks: the page makes no outside request.
"""

SEGMENTS = {
    "barbearia": {
        "match": r"\bbarb", "label": "Barbearia", "services": "Serviços",
        "intro": "Veja os serviços da casa e como chegar.",
    },
    "petshop": {
        "match": r"\bpet|veterin|banho e tosa", "label": "Pet shop", "services": "Serviços",
        "intro": "Veja os serviços para o seu pet e como chegar.",
    },
    "clinica": {
        "match": r"\bclinic|consultorio|odont|\bdent|fisio", "label": "Clínica", "services": "Atendimento",
        "intro": "Veja o que atendemos e onde fica a clínica.",
    },
    "restaurante": {
        "match": r"restaur|lanch|pizz|hamburg|churrasc", "label": "Restaurante", "services": "O que oferecemos",
        "intro": "Veja o que a casa oferece e como chegar.",
    },
}

# A segment outside the list keeps the barbershop look without naming a trade it may not have.
FALLBACK = {"label": "", "services": "Serviços", "intro": "Conheça os serviços disponíveis e encontre o endereço."}

BASE_CSS = """
:root{--sans:system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
--grotesk:"Helvetica Neue",Helvetica,Arial,Roboto,sans-serif;
--serif:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,"Noto Serif",serif;
--georgia:Georgia,"Times New Roman","Noto Serif",serif;
--cond:"DIN Condensed",Bahnschrift,"Roboto Condensed","Arial Narrow",sans-serif-condensed,Impact,sans-serif;
--mono:ui-monospace,"SF Mono","Cascadia Mono",Consolas,"Roboto Mono",monospace}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:24px;-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font:400 17px/1.6 var(--body);--line:color-mix(in srgb,var(--ink) 18%,transparent)}
h1,h2,h3,p,dl,dd{margin:0}
img{display:block;max-width:100%;height:auto}
a{color:inherit;text-underline-offset:.22em;text-decoration-thickness:1px}
.skip-link{position:fixed;top:12px;left:12px;z-index:20;transform:translateY(-180%);padding:12px 20px;background:var(--ink);color:var(--paper);font:600 15px/1.4 var(--sans);border:2px solid var(--paper)}
.skip-link:focus{transform:none}
main:focus{outline:none}
.page,main,.hero-copy,.hero-visual,.services,.service,.service h3,.quick>div,.visit>div{min-width:0}
.hero-copy,h1,h2,h3,.intro,.about-text,.quick dd,footer{overflow-wrap:anywhere}
.wrap{max-width:var(--max,1120px);margin:0 auto;padding-inline:clamp(20px,5vw,56px)}
.notice{padding:10px 18px;background:#1c1f1d;color:#fff;text-align:center;font:600 12px/1.4 var(--sans);letter-spacing:.03em}
.top-in{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px 28px;padding-block:20px}
.brand{display:flex;align-items:center;gap:14px;min-width:0;max-width:100%;font:600 17px/1.3 var(--display)}
.brand img{flex:none;max-width:80px;max-height:48px;width:auto;height:auto;object-fit:contain}
.brand span{overflow-wrap:anywhere}
.top nav{display:flex;flex-wrap:wrap;justify-content:center;gap:4px 22px;margin-left:auto;font:500 14px/1.3 var(--body)}
.top nav a{display:inline-flex;align-items:center;min-height:44px;text-decoration:none}.top nav a:hover{text-decoration:underline}
.hero-in{display:grid;gap:clamp(28px,5vw,72px);align-items:center;padding-block:clamp(44px,7vw,92px)}
.has-cover .hero-in{grid-template-columns:minmax(0,1.1fr) minmax(0,.9fr)}
.hero-visual img{width:100%;max-height:560px;object-fit:cover;border-radius:var(--r)}
.eyebrow{font:600 13px/1.3 var(--body);letter-spacing:.1em;text-transform:uppercase;color:var(--accent);margin-bottom:14px}
h1{text-wrap:balance;max-width:19ch}
.intro{color:var(--muted);font-size:1.06em;line-height:1.65;max-width:46ch;margin-top:22px;white-space:pre-line}
.actions{display:flex;flex-wrap:wrap;align-items:center;gap:12px 22px;margin-top:28px}
.btn{display:inline-flex;align-items:center;justify-content:center;min-height:48px;padding:14px 26px;background:var(--ink);color:var(--paper);font:600 15px/1.3 var(--body);text-align:center;text-decoration:none;border-radius:var(--r)}
.btn:hover{background:var(--accent)}
.btn.alt{padding:13px 25px;border:1px solid currentColor;background:transparent;color:inherit}
.btn.top-cta{padding:9px 18px;font-size:14px}
.btn.alt:hover{background:var(--ink);color:var(--paper);border-color:var(--ink)}
.block-in{padding-block:clamp(40px,6vw,80px)}
h2{font:600 clamp(24px,3vw,34px)/1.15 var(--display);margin-bottom:24px}
.services{display:grid;gap:12px}
.service{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:baseline;gap:6px 16px;max-width:100%}
.service h3{font:inherit}
.price{color:var(--muted);font-weight:400;max-width:100%;overflow-wrap:anywhere}
.about-text{max-width:54ch;font-size:clamp(18px,1.7vw,22px);line-height:1.55;white-space:pre-line}
.quick{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:24px 40px;padding-block:26px;border-block:1px solid var(--line)}
.quick dd{font-weight:600}
.quick a{margin-left:.35em;font-weight:400;font-size:.92em;white-space:nowrap}
.quick small{display:block;font-weight:400;opacity:.75}
.gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr));gap:18px}
.gallery img{width:100%;aspect-ratio:4/3;object-fit:cover;border-radius:var(--r)}
.visit{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:32px 40px}
.quick dt,.visit dt{font:600 12.5px/1.3 var(--body);letter-spacing:.08em;text-transform:uppercase;color:var(--muted);margin-bottom:7px}
.visit-lead{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:16px 32px;margin-bottom:30px}
.visit-lead h2,.visit-lead .actions{margin:0}
.visit dd{overflow-wrap:anywhere}
.map-link{display:inline-block;margin-top:6px;font-size:.92em}
footer .wrap{display:flex;flex-wrap:wrap;justify-content:space-between;gap:6px 24px;padding-block:24px 40px;font-size:14px;color:var(--muted)}
a:focus-visible{outline:3px solid currentColor;outline-offset:5px}
.dock{display:none}
.hero.no-cover .hero-in{grid-template-columns:minmax(0,1fr)}
.hero.no-cover .hero-copy{max-width:840px}
@media(min-width:1025px){.brand{max-width:42%}}
"""

# Comes after the template so the phone layout always wins.
MOBILE_CSS = """
@media(max-width:650px){body{font-size:16px;padding-bottom:calc(88px + env(safe-area-inset-bottom))}.hero-in,.has-cover .hero-in{grid-template-columns:minmax(0,1fr)}.gallery{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.hero h1{font-size:clamp(34px,10vw,48px);line-height:1.06;letter-spacing:-.025em}
.hero-in{gap:28px;padding-block:36px 40px}
.hero .intro{font-size:16px;line-height:1.65}
.hero .actions{gap:12px;margin-top:24px}
.hero .btn{flex:1 1 130px}
.hero-link{display:inline-flex;align-items:center;min-height:44px}
.top-in{gap:6px 16px;padding-block:14px}
.brand img{max-width:64px;max-height:40px}
.brand{font-size:16px}
.top nav{flex-basis:100%;justify-content:flex-start;column-gap:20px;font-size:13px}
.top-cta,.visit-lead .actions{display:none}
.top nav{margin-left:0}
.dock{display:flex;gap:8px;position:fixed;inset:auto 0 0;z-index:9;padding:10px 12px calc(10px + env(safe-area-inset-bottom));background:var(--paper);border-top:1px solid var(--line)}
.dock a{display:flex;align-items:center;justify-content:center;flex:1;min-width:0;min-height:46px;padding:12px 6px;border:1px solid var(--line);border-radius:var(--r);text-align:center;text-decoration:none;font:600 14px/1.2 var(--body)}
.dock a:first-child{background:var(--ink);border-color:var(--ink);color:var(--paper)}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
"""

TEMPLATE_CSS = {
    # Barbearia · navy and pole red, serif, portrait photo in a thin frame.
    ("barbearia", "classic"): """
:root{--ink:#14213a;--muted:#48546a;--paper:#f3f1ec;--accent:#a8261c;--panel:#e5e1d8;--display:var(--georgia);--body:var(--grotesk);--r:2px}
.quick-block{background:var(--ink);color:var(--paper)}
.quick{border:0}
.quick dt{color:inherit;opacity:.72}
body::before{content:"";display:block;height:8px;background:repeating-linear-gradient(135deg,var(--ink) 0 14px,var(--paper) 14px 20px,var(--accent) 20px 34px,var(--paper) 34px 40px)}
.top{border-bottom:1px solid var(--line)}
.brand{font-size:19px}
.hero-in{grid-template-columns:minmax(0,1.2fr) minmax(0,.8fr)}
h1{font:400 clamp(44px,6.2vw,84px)/1.02 var(--display);letter-spacing:-.02em}
.hero-visual img{aspect-ratio:4/5;outline:1px solid var(--ink);outline-offset:10px}
.services-block .block-in{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2.2fr);gap:20px 48px;border-top:1px solid var(--ink)}
h2{font:400 clamp(28px,3.2vw,40px)/1.1 var(--display)}
.services{grid-template-columns:repeat(2,minmax(0,1fr));gap:0 40px;align-content:start}
.service{padding:15px 0;border-bottom:1px solid var(--line);font:400 20px/1.3 var(--display)}
.visit-block{background:var(--panel)}
@media(max-width:650px){.services-block .block-in,.services{grid-template-columns:1fr}.hero-visual img{aspect-ratio:1}}
""",
    # Barbearia · dark poster, condensed capitals, services in two readable columns.
    ("barbearia", "editorial"): """
:root{--ink:#eeeae0;--muted:#aeaba2;--paper:#111312;--accent:#e2a93b;--panel:#1c1f1d;--display:var(--cond);--body:var(--grotesk);--r:0}
.quick{border-top:0}
.quick dt{color:var(--accent)}
.quick dd{font-size:1.08em}
.top{border-bottom:1px solid var(--line)}
.brand{font:700 20px/1.1 var(--display);font-stretch:75%;text-transform:uppercase;letter-spacing:.05em}
.hero-in,.has-cover .hero-in{grid-template-columns:1fr;gap:40px;padding-block:clamp(36px,5vw,64px)}
.hero-copy{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:end;gap:22px 48px}
.eyebrow,h1{grid-column:1/-1}.eyebrow{margin:0}
h1{font:700 clamp(54px,11vw,160px)/.88 var(--display);font-stretch:75%;text-transform:uppercase}
.intro,.actions{margin-top:0}
.hero-visual img{aspect-ratio:21/9;max-height:none}
.btn{text-transform:uppercase;letter-spacing:.08em;font-size:14px}
.btn{background:var(--accent)}
.btn:hover{background:var(--ink)}
.block-in{border-top:1px solid var(--line)}
h2{font:700 14px/1 var(--body);letter-spacing:.14em;text-transform:uppercase;color:var(--accent);margin-bottom:26px}
.services{grid-template-columns:repeat(2,minmax(0,1fr));gap:0 40px}
.service{padding:22px 0;border-top:1px solid var(--line);font:700 clamp(24px,3.4vw,42px)/1.12 var(--display);font-stretch:75%;text-transform:uppercase}
.price{font:500 15px/1.5 var(--body);font-stretch:normal;letter-spacing:.02em;color:var(--accent)}
.visit dd{font-size:1.1em}
@media(max-width:650px){.hero-copy,.services{grid-template-columns:minmax(0,1fr)}}
""",
    # Barbearia · one narrow column, plain list, address card.
    ("barbearia", "minimal"): """
:root{--ink:#16181a;--muted:#5a6165;--paper:#fbfbfa;--accent:#1f5a44;--panel:#eff0ee;--display:var(--sans);--body:var(--sans);--r:6px;--max:780px}
.quick{border:0;border-radius:var(--r);background:var(--panel);padding:24px 28px}
.quick-block{padding-top:36px}
.top{border-bottom:1px solid var(--line)}
.hero-in,.has-cover .hero-in{grid-template-columns:1fr;gap:36px;padding-block:clamp(44px,7vw,80px) 0}
h1{font:650 clamp(38px,6vw,62px)/1.04 var(--display);letter-spacing:-.03em}
.hero-visual img{aspect-ratio:16/9}
.block-in{padding-block:clamp(36px,5vw,60px) 0}
h2{font:650 22px/1.2 var(--display);letter-spacing:-.015em;margin-bottom:14px}
.services{gap:0;border-bottom:1px solid var(--line)}
.service{padding:14px 0;border-top:1px solid var(--line);font-size:19px;font-weight:500}
.visit{background:var(--panel);padding:clamp(22px,4vw,32px);border-radius:var(--r)}
.visit-block .block-in{padding-bottom:clamp(36px,5vw,60px)}
""",
    # Pet shop · sage and burnt orange, rounded shapes, services as cards.
    ("petshop", "classic"): """
:root{--ink:#1f3324;--muted:#4a5e4f;--paper:#eff4ec;--accent:#ab411d;--panel:#dde7d8;--display:var(--sans);--body:var(--sans);--r:20px}
.quick{border:0;border-radius:var(--r);background:var(--panel);padding:24px 28px}
.brand{font-weight:700;font-size:19px;letter-spacing:-.02em}
.eyebrow{letter-spacing:0;text-transform:none;font-size:16px}
h1{font:700 clamp(40px,5.6vw,72px)/1.02 var(--display);letter-spacing:-.04em}
.hero-visual img{aspect-ratio:1;border-radius:36px}
.btn{border-radius:99px;padding:15px 30px;font-size:16px}
.btn.alt{padding:14px 29px}
.btn{background:var(--accent)}
.btn:hover{background:var(--ink)}
h2{font:700 clamp(28px,3.6vw,44px)/1.08 var(--display);letter-spacing:-.035em}
.services{grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:14px}
.service{gap:10px;padding:22px 24px;border-radius:14px;background:var(--panel);font-size:18px;font-weight:600}
.visit{background:var(--ink);color:var(--paper);padding:clamp(26px,4.5vw,52px);border-radius:var(--r)}
.visit dt{color:inherit;opacity:.72}
.visit-block .block-in{padding-top:0}
""",
    # Pet shop · yellow page, heavy type, bordered blocks.
    ("petshop", "editorial"): """
:root{--ink:#1b1b1b;--muted:#403c2b;--paper:#ffd84a;--accent:#0f4c81;--panel:#fff3bf;--display:"Arial Black","Helvetica Neue",Arial,Roboto,sans-serif;--body:var(--grotesk);--r:14px}
.quick-block{background:var(--ink);color:var(--paper)}
.quick{border:0}
.quick dt{color:inherit;opacity:.72}
.visit-block .btn:not(.alt){background:var(--paper);color:var(--ink)}
.visit-block .btn.alt{border-color:currentColor}
.top{border-bottom:3px solid var(--ink)}
.brand{font:900 18px/1.1 var(--display)}
.hero-in,.has-cover .hero-in{grid-template-columns:1fr;gap:40px;padding-block:clamp(36px,6vw,72px)}
h1{font:900 clamp(38px,8.4vw,112px)/1 var(--display);letter-spacing:-.045em}
.intro{color:var(--ink);font-size:1.15em}
.hero-visual img{aspect-ratio:2/1;max-height:none;border:3px solid var(--ink)}
.btn{padding:16px 32px;font-size:17px}
.btn.alt{padding:13px 29px;border:3px solid var(--ink)}
h2{font:900 clamp(30px,4.6vw,58px)/1 var(--display);letter-spacing:-.04em;margin-bottom:28px}
.services{grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:14px}
.service{padding:24px;background:var(--panel);border:1px solid var(--ink);border-radius:var(--r);font:700 20px/1.35 var(--body)}
.gallery img{border:3px solid var(--ink)}
.visit-block{background:var(--ink);color:var(--paper)}
.visit dt{color:inherit;opacity:.72}
footer .wrap{color:var(--ink)}
""",
    # Pet shop · white and raspberry, photo first, services under a short rule.
    ("petshop", "minimal"): """
:root{--ink:#1d1b2e;--muted:#595669;--paper:#fcfcfd;--accent:#b01e52;--panel:#f2f0f3;--display:var(--sans);--body:var(--sans);--r:12px}
.quick{border-bottom:0}
.has-cover .hero-in{grid-template-columns:minmax(0,.9fr) minmax(0,1.1fr)}
.has-cover .hero-visual{order:-1}
.hero-visual img{aspect-ratio:4/3}
h1{font:700 clamp(36px,5vw,64px)/1.05 var(--display);letter-spacing:-.03em}
.btn{background:var(--accent)}.btn:hover{background:var(--ink)}
.block-in{border-top:1px solid var(--line)}
h2{font:700 clamp(22px,2.4vw,28px)/1.2 var(--display);letter-spacing:-.02em}
.services{grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:26px 32px}
.service{flex-direction:column;gap:2px;padding-top:14px;border-top:2px solid var(--accent);font-size:18px;font-weight:600}
.price{font-size:.9em}
@media(max-width:650px){.has-cover .hero-visual{order:0}}
""",
    # Clínica · navy bar, serif headings, services as quiet tiles, boxed address.
    ("clinica", "classic"): """
:root{--ink:#13283d;--muted:#485a6c;--paper:#f6f8fa;--accent:#1c6094;--panel:#e6ecf2;--display:var(--serif);--body:var(--sans);--r:4px}
.hero-in{padding-bottom:clamp(70px,9vw,120px)}
.quick{position:relative;margin-top:-38px;border:1px solid var(--line);border-radius:var(--r);background:var(--paper);padding:22px 28px}
.top{background:var(--ink);color:var(--paper)}
.hero{background:var(--panel)}
h1{font:400 clamp(38px,5vw,68px)/1.06 var(--display);letter-spacing:-.015em}
.hero-visual img{aspect-ratio:5/4}
.btn{background:var(--accent)}.btn:hover{background:var(--ink)}
h2{font:400 clamp(28px,3.2vw,40px)/1.12 var(--display);margin-bottom:28px}
.services{grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr))}
.service{padding:20px 22px;background:var(--panel);border-radius:var(--r);font:400 20px/1.3 var(--display)}
.visit{grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:0;border:1px solid var(--line);border-radius:var(--r);overflow:hidden}
.visit>div{margin:0 -1px -1px 0;border-right:1px solid var(--line);border-bottom:1px solid var(--line);padding:24px 26px}
""",
    # Clínica · light type, name set into the corner of the photo, green address band.
    ("clinica", "editorial"): """
:root{--ink:#1e2b26;--muted:#4c5b55;--paper:#eff3f0;--accent:#2a6450;--panel:#dee7e1;--display:var(--sans);--body:var(--sans);--r:0}
.quick dd{font:300 1.22em/1.35 var(--display)}
.quick a{font-size:.8em}
.visit-block .btn:not(.alt){background:var(--paper);color:var(--accent)}
h1{font:300 clamp(40px,6vw,86px)/1.04 var(--display);letter-spacing:-.035em}
.has-cover .hero-in{grid-template-columns:1fr;gap:0;padding-block:0 clamp(20px,3vw,40px);align-items:stretch}
.has-cover .hero-visual,.has-cover .hero-copy{grid-area:1/1}
.has-cover .hero-visual img{height:100%;min-height:460px;max-height:none;aspect-ratio:2/1}
.has-cover .hero-copy{z-index:1;align-self:end;justify-self:start;max-width:min(700px,84%);background:var(--paper);padding:clamp(26px,4vw,52px) clamp(26px,4vw,60px) 0 0}
.btn{background:var(--accent)}.btn:hover{background:var(--ink)}
h2{font:300 clamp(28px,3.6vw,48px)/1.1 var(--display);letter-spacing:-.03em;margin-bottom:26px}
.services-block .block-in{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:16px 48px}
.services{gap:0;align-content:start}
.service{padding:18px 0;border-top:1px solid var(--line);font:300 clamp(22px,2.6vw,32px)/1.2 var(--display)}
.visit-block{background:var(--accent);color:var(--paper)}
.visit dt{color:inherit;opacity:.78}
@media(max-width:650px){.has-cover .hero-visual,.has-cover .hero-copy{grid-area:auto}.has-cover .hero-visual img{min-height:0;aspect-ratio:4/3}.has-cover .hero-copy{max-width:none;padding:28px 0}.services-block .block-in{grid-template-columns:1fr}}
""",
    # Clínica · compact record: boxed facts, two-column list, no decoration.
    ("clinica", "minimal"): """
:root{--ink:#17191c;--muted:#53595f;--paper:#fdfdfc;--accent:#0d5c6b;--panel:#f1f2f0;--display:var(--grotesk);--body:var(--grotesk);--r:3px;--max:1000px}
.quick-block{padding-bottom:clamp(36px,5vw,60px)}
.quick{gap:0;padding:0;border:1px solid var(--line);border-radius:var(--r);overflow:hidden}
.quick>div{margin:0 -1px -1px 0;border-right:1px solid var(--line);border-bottom:1px solid var(--line);padding:18px 22px}
.top{border-bottom:2px solid var(--ink)}
.hero-in{padding-block:clamp(36px,5vw,60px)}
.has-cover .hero-in{grid-template-columns:minmax(0,1fr) minmax(0,340px)}
h1{font:700 clamp(32px,4.6vw,54px)/1.08 var(--display);letter-spacing:-.025em}
.hero-visual img{aspect-ratio:4/3}
.btn{background:var(--accent)}.btn:hover{background:var(--ink)}
.block-in{padding-block:0 clamp(36px,5vw,60px)}
h2{font:700 14px/1.3 var(--body);letter-spacing:.08em;text-transform:uppercase;margin-bottom:14px}
.visit{grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));gap:0;border:1px solid var(--line);border-radius:var(--r);overflow:hidden}
.visit>div{margin:0 -1px -1px 0;border-right:1px solid var(--line);border-bottom:1px solid var(--line);padding:20px 22px}
.services{display:block;columns:2 280px;column-gap:48px}
.service{break-inside:avoid;padding:11px 0;border-bottom:1px solid var(--line)}
""",
    # Restaurante · dark green, centred like a menu cover, italic serif.
    ("restaurante", "classic"): """
:root{--ink:#f2ecdd;--muted:#c5cab9;--paper:#1d3a2c;--accent:#e6bd6a;--panel:#274a39;--display:var(--serif);--body:var(--serif);--r:0}
.top-cta{display:none}
.top nav{margin:0}
.quick{text-align:center}
.visit-lead{flex-direction:column}
body{font-size:18px}
.top-in{flex-direction:column;text-align:center;padding-block:26px 18px;border-bottom:1px solid var(--line)}
.brand{font:400 22px/1.2 var(--display);letter-spacing:.02em}
.top nav{font:400 13px/1.2 var(--grotesk);letter-spacing:.14em;text-transform:uppercase}
.hero-in,.has-cover .hero-in{grid-template-columns:1fr;justify-items:center;text-align:center;gap:44px}
.eyebrow{display:flex;align-items:center;justify-content:center;gap:14px;font:400 13px/1.3 var(--grotesk);letter-spacing:.22em}
.eyebrow::before,.eyebrow::after{content:"";width:36px;height:1px;background:currentColor}
h1{font:italic 400 clamp(44px,7vw,98px)/1.08 var(--display);padding-bottom:.06em}
.intro{margin-inline:auto}.actions{justify-content:center}
.hero-visual{width:100%}.hero-visual img{aspect-ratio:2/1;max-height:none}
.btn{font-family:var(--grotesk);letter-spacing:.06em}
.btn{background:var(--accent)}.btn:hover{background:var(--ink)}
.block-in{text-align:center}
.about-text{margin-inline:auto}
h2{font:italic 400 clamp(30px,3.8vw,48px)/1.15 var(--display);margin-bottom:30px}
.services{max-width:620px;margin-inline:auto;gap:14px}
.service{flex-direction:column;align-items:center;gap:2px;font-size:23px;line-height:1.3}
.price{font-size:.72em;color:var(--accent)}
.service+.service::before{content:"";width:28px;height:1px;margin-bottom:12px;background:var(--accent)}
.visit-block .block-in{border-top:1px solid var(--line)}
.visit dt{font-family:var(--grotesk);letter-spacing:.18em}
footer .wrap{justify-content:center;text-align:center;border-top:1px solid var(--line)}
""",
    # Restaurante · cool grey and rust, tall photo beside the name, heading in a side rail.
    ("restaurante", "editorial"): """
:root{--ink:#20272a;--muted:#4f595d;--paper:#eceeed;--accent:#98391f;--panel:#dbdfde;--display:var(--georgia);--body:var(--grotesk);--r:0}
.quick{border:0;border-top:3px solid var(--ink)}
.visit-lead{display:block}
.visit-lead .actions{flex-direction:column;align-items:flex-start;margin-top:18px}
.top{border-bottom:3px solid var(--ink)}
.brand{font:700 15px/1.2 var(--body);letter-spacing:.12em;text-transform:uppercase}
.has-cover .hero-in{grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:stretch;padding-block:0}
.has-cover .hero-copy{align-self:center;padding-block:clamp(40px,7vw,100px)}
.hero-visual{position:relative;min-height:min(70vh,560px)}
.hero-visual img{position:absolute;inset:0;height:100%;max-height:none}
.eyebrow{font:italic 400 20px/1.3 var(--display);letter-spacing:0;text-transform:none}
h1{font:400 clamp(40px,4.8vw,70px)/1.04 var(--display);letter-spacing:-.025em}
.block-in{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,3fr);gap:16px 40px;border-top:3px solid var(--ink)}
h2{font:700 14px/1.3 var(--body);letter-spacing:.12em;text-transform:uppercase;margin:6px 0 0}
.services{display:block;columns:2 240px;column-gap:40px}
.service{break-inside:avoid;flex-direction:column;gap:0;padding-bottom:14px;font:400 clamp(22px,2.4vw,30px)/1.25 var(--display)}
.price{font:400 15px/1.4 var(--body)}
@media(max-width:650px){.block-in{grid-template-columns:1fr}.has-cover .hero-copy{padding-block:40px 0}.hero-visual{min-height:0}.hero-visual img{position:static;height:auto;aspect-ratio:4/3}.has-cover .hero-in{padding-bottom:40px}}
""",
    # Restaurante · counter ticket: monospace, dashed rules, one narrow strip of paper.
    ("restaurante", "minimal"): """
:root{--ink:#1b1b1b;--muted:#50504b;--paper:#fbfbf7;--accent:#0b6b3a;--panel:#e6e6e0;--display:var(--mono);--body:var(--mono);--r:0;--max:640px}
.top-cta{display:none}
.top nav{margin:0}
.quick{grid-template-columns:1fr;gap:14px;border:0;border-top:1px dashed var(--ink)}
.visit-lead{display:block}
.visit-lead .actions{margin-top:14px}
body{background:var(--panel);font-size:15px}
.page{max-width:640px;margin:clamp(0px,4vw,48px) auto;background:var(--paper)}
.page::after{content:"";display:block;height:10px;background:linear-gradient(135deg,transparent 50%,var(--panel) 50%) 0 0/14px 10px,linear-gradient(225deg,transparent 50%,var(--panel) 50%) 0 0/14px 10px}
.wrap{padding-inline:clamp(20px,6vw,44px)}
.top-in{padding-block:22px;border-bottom:1px dashed var(--ink)}
.brand{font-weight:700;text-transform:uppercase}
.top nav{font-size:13px;gap:18px}
.hero-in,.has-cover .hero-in{grid-template-columns:1fr;gap:26px;padding-block:34px}
.eyebrow{color:var(--muted);letter-spacing:.12em}
h1{font:700 clamp(28px,6vw,42px)/1.12 var(--display);text-transform:uppercase}
.intro{font-size:1em}
.hero-visual img{aspect-ratio:16/10}
.actions{flex-direction:column;align-items:stretch;gap:14px;text-align:center}
.btn{background:var(--accent);padding:15px}.btn:hover{background:var(--ink)}
.btn.alt{padding:14px;border-style:dashed}
.price{color:var(--ink)}
.block-in{padding-block:28px;border-top:1px dashed var(--ink)}
h2{font:700 15px/1.3 var(--body);letter-spacing:.1em;text-transform:uppercase;margin-bottom:12px}
.services{gap:0}
.service{padding:9px 0;font-size:16px}
.service+.service{border-top:1px dotted var(--ink)}
.gallery{grid-template-columns:1fr 1fr;gap:8px}
.visit{grid-template-columns:1fr;gap:18px}
footer .wrap{border-top:1px dashed var(--ink);padding-block:20px 28px}
""",
}
