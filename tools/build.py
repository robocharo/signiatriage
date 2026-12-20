#!/usr/bin/env python3
"""
Signia Solutions — static site builder.

Why this exists: the site ships as plain HTML with no runtime dependencies, but
the header, footer, icon sprite and SEO scaffolding must be byte-identical on
every page. Hand-copying them is how nav links and schema drift apart. This
script composes each page from one set of partials and writes finished, fully
static HTML to the repository root.

    python tools/build.py

No packages required — standard library only. Re-run it after editing anything
under tools/. Never hand-edit the generated .html files in the site root; edit
tools/pages/<name>.html or tools/partials/ and rebuild.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTIALS = ROOT / "tools" / "partials"
PAGES = ROOT / "tools" / "pages"

SITE_URL = "https://signiasolutions.com"
SITE_NAME = "Signia Solutions"
OG_IMAGE = f"{SITE_URL}/assets/img/og-default.png"

# IndexNow (https://www.indexnow.org) — lets Bing, Yandex, Seznam, Naver etc. learn
# about changed URLs immediately instead of waiting for a crawl. The key is PUBLIC
# by design: search engines fetch /<key>.txt to confirm we own the host. The deploy
# workflow submits the sitemap URLs to api.indexnow.org after every successful
# deploy. Changing the key just means the next submission uses the new file.
INDEXNOW_KEY = "582f00d27c24de85e1219bcb5cf2f31c"

# --------------------------------------------------------------------------
# Page manifest — one entry per URL.
#   out      : path written, relative to the repo root
#   url      : canonical path (must match sitemap.xml)
#   nav      : which primary nav item gets aria-current="page" ("" for none)
#   priority : sitemap priority
#   changefreq: sitemap change frequency
#   noindex  : True to exclude from search engines AND from the sitemap
# --------------------------------------------------------------------------
PAGES_MANIFEST = [
    {
        "src": "index.html",
        "out": "index.html",
        "url": "/",
        "nav": "",
        "title": "Daytime & After-Hours RN Triage for Senior Living and HCBS | Signia",
        "description": "Experienced RNs answer your staff's calls during the day and after hours, for senior living and HCBS settings. Real-time documentation, state-compliant.",
        "og_title": "Daytime & After-Hours RN Triage | Signia Solutions",
        "og_description": "Experienced RNs answer your staff's calls, day and night, with clear directions and real-time documentation. Now offering daytime triage.",
        "priority": "1.0",
        "changefreq": "monthly",
    },
    {
        "src": "nurse-triage.html",
        "out": "nurse-triage/index.html",
        "url": "/nurse-triage/",
        "nav": "/nurse-triage/",
        "title": "Daytime & After-Hours RN Triage | Signia Solutions",
        "description": "RN triage for assisted living, memory care, group homes and specialized living, now during the day as well as nights, weekends and holidays.",
        "og_title": "Daytime & After-Hours Nurse Triage | Signia Solutions",
        "og_description": "Not a call center — clinical partnership. See the five-step workflow our RNs follow on every call, day or night.",
        "priority": "0.9",
        "changefreq": "monthly",
    },
    {
        "src": "staffing.html",
        "out": "staffing/index.html",
        "url": "/staffing/",
        "nav": "/staffing/",
        "title": "Supplemental Nurse & Caregiver Staffing in Minnesota | Signia Solutions",
        "description": "On-site staffing for senior living and HCBS: RNs, LPNs, nursing assistants, med aides and caregivers from a registered Minnesota Supplemental Nursing Services Agency.",
        "og_title": "Staffing — Nurses, Aides & Caregivers On Your Floor | Signia Solutions",
        "og_description": "Credential-verified, background-studied staff to cover call-outs, open shifts, leaves and high-acuity stretches. On call and on site.",
        "priority": "0.9",
        "changefreq": "monthly",
    },
    {
        "src": "who-we-are.html",
        "out": "who-we-are/index.html",
        "url": "/who-we-are/",
        "nav": "/who-we-are/",
        "title": "Who We Are | Signia Solutions RN Triage",
        "description": "Signia Solutions closes the clinical support gap in senior living and HCBS settings. Meet our values, who we serve and how we partner with you.",
        "og_title": "Who We Are | Signia Solutions",
        "og_description": "Experienced RNs closing the clinical support gap, day and after hours. Every call. Every shift. Day and night.",
        "priority": "0.8",
        "changefreq": "yearly",
    },
    {
        "src": "careers.html",
        "out": "careers/index.html",
        "url": "/careers/",
        "nav": "/careers/",
        "title": "Nursing Careers — Remote RN Triage Jobs | Signia Solutions",
        "description": "Join a team of experienced triage nurses. Supportive culture, competitive compensation and real professional growth. Apply today.",
        "og_title": "Start Your Journey — Nursing Careers at Signia Solutions",
        "og_description": "Experienced, compassionate nurses wanted. Supportive environment, competitive compensation, room to grow.",
        "priority": "0.7",
        "changefreq": "monthly",
    },
    {
        "src": "contact.html",
        "out": "contact/index.html",
        "url": "/contact/",
        "nav": "/contact/",
        "title": "Contact Signia Solutions | Daytime & After-Hours RN Triage",
        "description": "Talk to our team about daytime or after-hours RN triage for your community or program. Call (763) 308-3282 — most inquiries answered within one business day.",
        "og_title": "Contact Signia Solutions",
        "og_description": "We're here when your community needs us. Call (763) 308-3282 or send us a message.",
        "priority": "0.8",
        "changefreq": "yearly",
    },
    {
        "src": "privacy.html",
        "out": "privacy/index.html",
        "url": "/privacy/",
        "nav": "",
        "title": "Privacy Policy | Signia Solutions",
        "description": "How Signia Solutions collects, uses and protects information submitted through signiasolutions.com.",
        "priority": "0.2",
        "changefreq": "yearly",
    },
    {
        "src": "accessibility.html",
        "out": "accessibility/index.html",
        "url": "/accessibility/",
        "nav": "",
        "title": "Accessibility Statement | Signia Solutions",
        "description": "Our commitment to WCAG 2.2 AA accessibility on signiasolutions.com, and how to tell us about a barrier you hit.",
        "priority": "0.2",
        "changefreq": "yearly",
    },
    {
        "src": "404.html",
        "out": "404.html",
        "url": "/404.html",
        "nav": "",
        "title": "Page Not Found | Signia Solutions",
        "description": "That page could not be found.",
        "noindex": True,
    },
]

HEAD_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">

<title>{title}</title>
<meta name="description" content="{description}">
<link rel="canonical" href="{canonical}">
<meta name="robots" content="{robots}">
<meta name="theme-color" content="#38a6e9">
<meta name="author" content="Signia Solutions">

<!-- Open Graph / Twitter -->
<meta property="og:type" content="website">
<meta property="og:site_name" content="Signia Solutions">
<meta property="og:locale" content="en_US">
<meta property="og:url" content="{canonical}">
<meta property="og:title" content="{og_title}">
<meta property="og:description" content="{og_description}">
<meta property="og:image" content="{og_image}">
<meta property="og:image:alt" content="Signia Solutions — daytime and after-hours RN triage for senior living and HCBS">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{og_title}">
<meta name="twitter:description" content="{og_description}">
<meta name="twitter:image" content="{og_image}">

<!-- Icons -->
<link rel="icon" href="/assets/img/favicon-32.png" sizes="32x32">
<link rel="icon" href="/assets/img/signia-mark.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="/assets/img/apple-touch-icon.png">
<link rel="manifest" href="/site.webmanifest">

<link rel="stylesheet" href="/assets/css/site.css?v={css_v}">
<script src="/assets/js/site.js?v={js_v}" defer></script>

<script type="application/ld+json">
{jsonld}
</script>
</head>
<body>

<a class="skip-link" href="#main">Skip to main content</a>

"""


# --------------------------------------------------------------------------
# Structured data
# --------------------------------------------------------------------------
ADDRESS = {
    "@type": "PostalAddress",
    "streetAddress": "10405 6th Ave N",
    "addressLocality": "Plymouth",
    "addressRegion": "MN",
    "postalCode": "55441",
    "addressCountry": "US",
}

ORGANIZATION = {
    "@type": "Organization",
    "@id": f"{SITE_URL}/#organization",
    "name": SITE_NAME,
    "url": f"{SITE_URL}/",
    "logo": {
        "@type": "ImageObject",
        "url": f"{SITE_URL}/assets/img/icon-512.png",
        "width": 512,
        "height": 512,
    },
    "description": "Signia Solutions provides RN-led triage and on-site supplemental staffing for senior living communities and customized HCBS settings — experienced nurses, aides and caregivers, on call and on site, with real-time documentation.",
    "telephone": "+1-763-308-3282",
    "faxNumber": "+1-612-395-5381",
    "email": "hi@signiasolutions.com",
    "address": ADDRESS,
    "areaServed": {"@type": "Country", "name": "United States"},
    "knowsAbout": [
        "Registered nurse telephone triage",
        "Daytime nurse triage",
        "After-hours nurse triage",
        "Supplemental nursing services agency",
        "Supplemental healthcare staffing",
        "Temporary nurse, aide and caregiver staffing",
        "Home and community-based services (HCBS)",
        "Group homes and specialized living",
        "Assisted living and memory care",
        "Independent living with clinical oversight",
    ],
}

LOCAL_BUSINESS = {
    "@type": ["MedicalBusiness", "LocalBusiness"],
    "@id": f"{SITE_URL}/#localbusiness",
    "name": SITE_NAME,
    "parentOrganization": {"@id": f"{SITE_URL}/#organization"},
    "url": f"{SITE_URL}/",
    "image": f"{SITE_URL}/assets/img/icon-512.png",
    "telephone": "+1-763-308-3282",
    "email": "hi@signiasolutions.com",
    "priceRange": "$$",
    "address": ADDRESS,
    "openingHoursSpecification": [
        {
            "@type": "OpeningHoursSpecification",
            "dayOfWeek": [
                "Monday", "Tuesday", "Wednesday", "Thursday",
                "Friday", "Saturday", "Sunday",
            ],
            "opens": "00:00",
            "closes": "23:59",
            "description": "RN triage line available to partner communities during the day and after hours, including nights, weekends and holidays.",
        }
    ],
}

WEBSITE = {
    "@type": "WebSite",
    "@id": f"{SITE_URL}/#website",
    "url": f"{SITE_URL}/",
    "name": SITE_NAME,
    "publisher": {"@id": f"{SITE_URL}/#organization"},
    "inLanguage": "en-US",
}

SERVICE = {
    "@type": "Service",
    "@id": f"{SITE_URL}/nurse-triage/#service",
    "name": "Daytime and After-Hours RN Triage",
    "serviceType": "Registered nurse telephone triage",
    "provider": {"@id": f"{SITE_URL}/#organization"},
    "areaServed": {"@type": "Country", "name": "United States"},
    "audience": {
        "@type": "Audience",
        "audienceType": (
            "Independent living, assisted living and memory care operators, and customized "
            "HCBS providers including group homes and specialized living"
        ),
    },
    "url": f"{SITE_URL}/nurse-triage/",
    "description": (
        "RN-led triage during the day and after hours, with clear directions for staff, "
        "real-time documentation and leadership notifications, custom escalation pathways, "
        "policies and procedures, and quality reporting. After-hours coverage is a flat "
        "monthly fee aligned to census; daytime coverage is billed only for the days it is used."
    ),
    "hasOfferCatalog": {
        "@type": "OfferCatalog",
        "name": "Daytime and after-hours RN triage",
        "itemListElement": [
            {"@type": "Offer", "itemOffered": {"@type": "Service", "name": n}}
            for n in [
                "Daytime RN triage",
                "After-hours RN triage: nights, weekends and holidays",
                "Clear, evidence-based guidance for staff",
                "Documentation and leadership notifications",
                "Custom escalation pathways, policies and procedures",
                "Quality reporting and analytics",
                "Flat monthly after-hours pricing and pay-as-you-go daytime coverage",
            ]
        ],
    },
}

STAFFING_SERVICE = {
    "@type": "Service",
    "@id": f"{SITE_URL}/staffing/#service",
    "name": "Supplemental Healthcare Staffing",
    "serviceType": "Supplemental nursing and caregiver staffing",
    "provider": {"@id": f"{SITE_URL}/#organization"},
    "areaServed": {"@type": "State", "name": "Minnesota"},
    "audience": {
        "@type": "Audience",
        "audienceType": (
            "Assisted living, memory care, nursing and boarding care homes, and "
            "community-based care providers"
        ),
    },
    "url": f"{SITE_URL}/staffing/",
    "description": (
        "On-site supplemental staffing from a registered Minnesota Supplemental Nursing "
        "Services Agency: registered and licensed practical nurses, nursing assistants and "
        "aides, medication aides, and caregivers — credential-verified and background-studied "
        "— to cover call-outs, open shifts, leaves, high-acuity stretches and vacancies."
    ),
    "hasOfferCatalog": {
        "@type": "OfferCatalog",
        "name": "Supplemental healthcare staffing",
        "itemListElement": [
            {"@type": "Offer", "itemOffered": {"@type": "Service", "name": n}}
            for n in [
                "Registered nurse (RN) staffing",
                "Licensed practical nurse (LPN) staffing",
                "Certified nursing assistant and home health aide staffing",
                "Medication aide staffing",
                "Caregiver and direct support staffing",
            ]
        ],
    },
}

# Answers here are the ones a person actually asks before buying. They are also
# what an AI answer engine will quote, so each one stands alone without context.
FAQ_ITEMS = [
    (
        "What is RN triage?",
        "RN triage gives your staff a registered nurse to call whenever a resident's or client's condition "
        "changes and no nurse is on site. The RN assesses the person's symptoms, determines "
        "urgency, gives staff clear step-by-step directions, recommends a safe next action and "
        "documents the call in real time for leadership. It is clinical decision support, not "
        "an answering service that takes a message.",
    ),
    (
        "Do you offer daytime triage or only after hours?",
        "Both. Signia Solutions now offers daytime RN triage, for when your nurse is off site, "
        "in meetings or trainings, covering several buildings or busy with another resident or client, "
        "alongside after-hours triage for nights, weekends and holidays. Daytime coverage can "
        "be switched on and off as your facility needs it, including intermittently, and "
        "costs a fraction of an RN's hourly wage.",
    ),
    (
        "How is Signia Solutions different from an answering service or call center?",
        "An answering service records a message and passes it along. Signia's calls are answered "
        "by an experienced registered nurse who assesses the situation, applies evidence-based "
        "clinical guidance and your community's own policies, procedures and escalation pathways, "
        "and gives "
        "your staff a specific next step. Every call is documented and sent to leadership.",
    ),
    (
        "Does nurse triage reduce unnecessary ER transfers?",
        "That is the intent. Many transfers happen because staff feel uncertain or "
        "families feel anxious rather than because the person needs an emergency department. "
        "An on-call RN helps staff distinguish true emergencies from concerns that can be safely "
        "monitored on site, which reduces stress, cost and hospital exposure for residents and clients.",
    ),
    (
        "Which settings does Signia Solutions serve?",
        "Senior living communities, including independent living with clinical oversight, "
        "assisted living and memory care, and customized HCBS settings, including group homes "
        "and specialized living. The model works for a single home or community as well as an "
        "operator running many buildings across markets.",
    ),
    (
        "What services does Signia Solutions offer?",
        "RN triage, during the day and after hours. Experienced registered nurses answer your "
        "staff's calls, give clear directions and document every call in real time, in line "
        "with state regulations. You can choose daytime coverage, after-hours coverage "
        "(nights, weekends and holidays), or both.",
    ),
    (
        "How does Signia Solutions pricing work?",
        "After-hours triage is a flat monthly fee aligned to your census, built from RN wage "
        "economics. That gives you a predictable monthly cost rather than per-call billing that "
        "spikes in a hard month. Daytime triage costs a fraction of an RN's hourly wage, and "
        "you only pay for the days you switch it on. Contact us for a quote for your community.",
    ),
    (
        "Do your nurses follow our escalation policies?",
        "Yes. We operate as an extension of your team, following your policies, procedures and "
        "escalation pathways. Your on-call tree, your notification thresholds and your clinical standards "
        "are built into the workflow before the first call, so decisions align with how your "
        "community already works.",
    ),
    (
        "What happens after a call is completed?",
        "Every call is documented and sent to leadership for transparency and follow-through. If "
        "the situation requires leadership involvement or emergency services, the RN initiates "
        "the appropriate pathway under your policies and procedures at the time of the call "
        "rather than waiting for morning.",
    ),
    (
        "Where is Signia Solutions located?",
        "Signia Solutions is based at 10405 6th Ave N, Plymouth, Minnesota 55441. "
        "You can reach us at (763) 308-3282.",
    ),
]

# Staffing-page FAQ. Separate list so the /staffing/ page carries its own FAQPage
# schema and visible answers without competing with the triage FAQ.
STAFFING_FAQ_ITEMS = [
    (
        "What kind of staff can Signia place?",
        "Registered nurses (RNs) and licensed practical nurses (LPNs), certified nursing "
        "assistants and home health aides, medication aides, and caregivers and direct "
        "support staff. Every person is credential-verified and background-studied to "
        "Minnesota requirements before they work a shift.",
    ),
    (
        "Is Signia a licensed staffing agency?",
        "Signia Solutions is a registered Minnesota Supplemental Nursing Services Agency. We "
        "verify each clinician's license and complete the background studies your setting "
        "requires, so the people we send meet the standards your community and the state expect.",
    ),
    (
        "What settings do you staff?",
        "Assisted living, memory care, nursing and boarding care homes, and community-based "
        "care settings. We match the role and care level to your setting, whether you run a "
        "single community or several buildings.",
    ),
    (
        "How fast can you fill a shift?",
        "It depends on the role, the timing and your setting, so the honest answer is to call "
        "us and we'll tell you what we can do. We work from a pool of already-vetted staff to "
        "match your request as quickly as we responsibly can, rather than sending the first "
        "available name.",
    ),
    (
        "Do your staff follow our policies and procedures?",
        "Yes. Our staff work as an extension of your team, following your policies, procedures "
        "and routines, so a shift we cover still runs the way your community runs it.",
    ),
    (
        "Can we use staffing and nurse triage together?",
        "Yes, and many communities do. The same team that answers your RN triage calls can "
        "staff your floor, so Signia covers you on call and on site from one partner.",
    ),
    (
        "How is staffing billed?",
        "You're billed an agreed rate for the hours our staff actually work, with no "
        "per-call or hidden fees. Contact us with your role, setting and shifts and we'll "
        "put a quote in front of you.",
    ),
]


def faqpage(canonical: str, items: list) -> dict:
    return {
        "@type": "FAQPage",
        "@id": f"{canonical}#faq",
        "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in items
        ],
    }


def breadcrumb(url: str, label: str) -> dict:
    items = [
        {
            "@type": "ListItem",
            "position": 1,
            "name": "Home",
            "item": f"{SITE_URL}/",
        }
    ]
    if url != "/":
        items.append(
            {
                "@type": "ListItem",
                "position": 2,
                "name": label,
                "item": f"{SITE_URL}{url}",
            }
        )
    return {"@type": "BreadcrumbList", "@id": f"{SITE_URL}{url}#breadcrumb", "itemListElement": items}


def page_jsonld(page: dict) -> str:
    url = page["url"]
    canonical = f"{SITE_URL}/" if url == "/" else f"{SITE_URL}{url}"

    page_types = {
        "/": "WebPage",
        "/nurse-triage/": "WebPage",
        "/staffing/": "WebPage",
        "/who-we-are/": "AboutPage",
        "/careers/": "WebPage",
        "/contact/": "ContactPage",
        "/privacy/": "WebPage",
        "/accessibility/": "WebPage",
    }

    webpage = {
        "@type": page_types.get(url, "WebPage"),
        "@id": f"{canonical}#webpage",
        "url": canonical,
        "name": page["title"],
        "isPartOf": {"@id": f"{SITE_URL}/#website"},
        "about": {"@id": f"{SITE_URL}/#organization"},
        "description": page["description"],
        "inLanguage": "en-US",
        "breadcrumb": {"@id": f"{SITE_URL}{url}#breadcrumb"},
    }

    graph = [ORGANIZATION, LOCAL_BUSINESS, WEBSITE, webpage, breadcrumb(url, page.get("crumb", page["title"]))]

    if url in ("/", "/nurse-triage/"):
        graph.append(SERVICE)
    if url in ("/", "/staffing/"):
        graph.append(STAFFING_SERVICE)

    # Each FAQPage lives on exactly one URL. Duplicating the same Q&A set across
    # pages competes with itself and Google treats it as a quality signal. The
    # triage and staffing pages carry different question sets, so each is unique.
    if url == "/nurse-triage/":
        graph.append(faqpage(canonical, FAQ_ITEMS))
    if url == "/staffing/":
        graph.append(faqpage(canonical, STAFFING_FAQ_ITEMS))

    return json.dumps({"@context": "https://schema.org", "@graph": graph}, indent=2, ensure_ascii=False)


def render_faq(items: list) -> str:
    """Render the visible FAQ from the same source list that feeds FAQPage
    schema. Google requires the answer text to be present on the page; keeping
    one source of truth is what guarantees the markup never outruns the copy."""
    blocks = []
    for q, a in items:
        blocks.append(
            "        <details>\n"
            f"          <summary>{q}</summary>\n"
            f'          <div class="faq__body"><p>{a}</p></div>\n'
            "        </details>"
        )
    return "\n".join(blocks)


def mark_active(header_html: str, nav_href: str) -> str:
    if not nav_href:
        return header_html
    return header_html.replace(
        f'<li><a href="{nav_href}">',
        f'<li><a href="{nav_href}" aria-current="page">',
        1,
    )


def asset_version(rel: str) -> str:
    """Short content hash appended to the CSS/JS URLs.

    Without it a browser serves a cached stylesheet after a deploy and the change
    looks like it never shipped. The hash moves only when the file does, so
    caching stays aggressive and correctness stops depending on anyone
    remembering to hard-refresh.

    Line endings are normalised before hashing. Git stores LF but checks out CRLF
    on Windows (core.autocrlf=true), so hashing raw bytes made the token depend on
    WHICH MACHINE ran the build rather than on the file's content: site.js hashed
    to 9e1a1c72 on a CRLF checkout and 40a05d94 on an LF one, from a byte-identical
    blob. The committed HTML then flip-flopped between the two, and a build on one
    machine looked like a change on the other. Normalising makes the hash a
    property of the content, which is the only thing it was ever meant to track.
    """
    raw = (ROOT / rel).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()[:8]


def build() -> int:
    css_v = asset_version("assets/css/site.css")
    js_v = asset_version("assets/js/site.js")
    sprite = (PARTIALS / "sprite.html").read_text(encoding="utf-8").rstrip()
    header = (PARTIALS / "header.html").read_text(encoding="utf-8").rstrip()
    footer = (PARTIALS / "footer.html").read_text(encoding="utf-8").rstrip()

    written = []
    for page in PAGES_MANIFEST:
        body = (PAGES / page["src"]).read_text(encoding="utf-8").rstrip()
        body = body.replace("<!--FAQ-->", render_faq(FAQ_ITEMS))
        body = body.replace("<!--FAQ-STAFFING-->", render_faq(STAFFING_FAQ_ITEMS))
        url = page["url"]
        canonical = f"{SITE_URL}/" if url == "/" else f"{SITE_URL}{url}"
        robots = (
            "noindex, follow"
            if page.get("noindex")
            else "index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1"
        )

        head = HEAD_TEMPLATE.format(
            title=page["title"],
            description=page["description"],
            canonical=canonical,
            robots=robots,
            og_title=page.get("og_title", page["title"]),
            og_description=page.get("og_description", page["description"]),
            og_image=OG_IMAGE,
            jsonld=page_jsonld(page),
            css_v=css_v,
            js_v=js_v,
        )

        html = (
            head
            + sprite
            + "\n\n"
            + mark_active(header, page["nav"])
            + "\n\n"
            + body
            + "\n\n"
            + footer
            + "\n\n</body>\n</html>\n"
        )

        out = ROOT / page["out"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        written.append((page["out"], len(html)))

    write_sitemap()
    write_llms_txt()
    write_indexnow_key()
    for name, size in written:
        print(f"  built  {name:<32} {size:>7,} bytes")
    print(f"  built  {'sitemap.xml':<32}")
    print(f"  built  {'llms.txt':<32}")
    print(f"  built  {INDEXNOW_KEY + '.txt':<32}")
    print(f"\n{len(written)} pages written to {ROOT}")
    return 0


def write_sitemap() -> None:
    from datetime import date

    today = date.today().isoformat()
    rows = []
    for page in PAGES_MANIFEST:
        if page.get("noindex"):
            continue
        url = page["url"]
        loc = f"{SITE_URL}/" if url == "/" else f"{SITE_URL}{url}"
        rows.append(
            "  <url>\n"
            f"    <loc>{loc}</loc>\n"
            f"    <lastmod>{today}</lastmod>\n"
            f"    <changefreq>{page.get('changefreq', 'monthly')}</changefreq>\n"
            f"    <priority>{page.get('priority', '0.5')}</priority>\n"
            "  </url>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(rows)
        + "\n</urlset>\n"
    )
    (ROOT / "sitemap.xml").write_text(xml, encoding="utf-8")


def write_llms_txt() -> None:
    """/llms.txt (https://llmstxt.org) — a plain-Markdown brief for AI assistants
    (ChatGPT, Perplexity, Claude, Copilot) so they describe Signia accurately.

    Built ONLY from data that already drives the pages and schema — the page
    manifest, ORGANIZATION/ADDRESS and FAQ_ITEMS — so it can never say anything
    the site itself does not. Edit those sources, not this output."""
    a = ADDRESS
    lines = [
        f"# {SITE_NAME}",
        "",
        f"> {ORGANIZATION['description']}",
        "",
        "## Contact",
        "",
        f"- Address: {a['streetAddress']}, {a['addressLocality']}, {a['addressRegion']} {a['postalCode']}",
        f"- Phone: {ORGANIZATION['telephone']}",
        f"- Email: {ORGANIZATION['email']}",
        f"- Website: {SITE_URL}/",
        "",
        "## Pages",
        "",
    ]
    for page in PAGES_MANIFEST:
        if page.get("noindex"):
            continue
        url = f"{SITE_URL}/" if page["url"] == "/" else f"{SITE_URL}{page['url']}"
        lines.append(f"- [{page['title']}]({url}): {page['description']}")
    lines += ["", "## Frequently asked questions", ""]
    for q, ans in FAQ_ITEMS:
        lines += [f"### {q}", "", ans, ""]
    (ROOT / "llms.txt").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def write_indexnow_key() -> None:
    """The IndexNow ownership file: /<key>.txt whose only content is the key."""
    for old in ROOT.glob("*.txt"):
        if (old.name != f"{INDEXNOW_KEY}.txt" and len(old.stem) == 32
                and all(c in "0123456789abcdef" for c in old.stem)):
            old.unlink()  # a previous key's file, if the key was ever rotated
    (ROOT / f"{INDEXNOW_KEY}.txt").write_text(INDEXNOW_KEY, encoding="utf-8")


if __name__ == "__main__":
    sys.exit(build())
