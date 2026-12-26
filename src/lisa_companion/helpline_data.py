"""The checked helpline data, one entry per country.

This module imports nothing from Lisa so that ``safety`` (for the disclaimer) and
``helplines`` can both use it. The country lists in ``--help`` and in the disclaimer are
generated from ``COUNTRIES``, so a new country is one edit in code. The prose lists in
README.md and docs/ are checked by tests/test_helplines.py.

Every number below must be checked against the service's own site (or a government health
site) on the date given, and the page must be listed in ``sources``. Do not add a number that
was not verified. Hours are stated only when that page states them.

Abuse lines (``abuse_lines``) were verified on 2026-12-07. Not included because no number could be
checked on an official site that day: Canada and India (no single national line found), and
the RAINN site itself (rainn.org refused automated reads; the US sexual-assault number was
checked on the US government page womenshealth.gov instead). Canada and India show only the
emergency line and findahelpline.com.
"""

from __future__ import annotations

from dataclasses import dataclass

EMERGENCY = "If you are in immediate danger, call your local emergency number."
# The same line for danger replies (#80, #105): the reader may be the person who could hurt
# someone, so it says "someone", not "you".
DANGER_EMERGENCY = "If someone is in immediate danger, call your local emergency number."


@dataclass(frozen=True)
class Country:
    code: str
    name: str
    lines: tuple[str, ...]
    emergency: str  # shown instead of the generic emergency line when verified
    sources: tuple[str, ...]
    # Domestic-abuse / sexual-violence lines shown when someone says they are being hurt (#80).
    # Same rule as ``lines``: verified on the page in ``abuse_sources``, hours only if stated.
    # Empty when no number could be verified on an official site; Lisa then shows only the
    # emergency line and findahelpline.com.
    abuse_lines: tuple[str, ...] = ()
    abuse_sources: tuple[str, ...] = ()
    # Emergency line for danger replies when ``emergency`` talks about self-harm (GB).
    danger_emergency: str = ""


COUNTRIES: dict[str, Country] = {
    # verified 2026-12-05
    "US": Country(
        "US",
        "the US",
        (
            "Call or text 988 (Suicide & Crisis Lifeline, free, 24/7), or chat at "
            "https://988lifeline.org",
            "Crisis Text Line: text HOME to 741741 (free, 24/7)",
        ),
        "If you are in immediate danger, call 911.",
        (
            "https://www.samhsa.gov/mental-health/988/key-messages",
            "https://www.nimh.nih.gov/health/publications/depression",
            "https://www.crisistextline.org/",
        ),
        abuse_lines=(
            "National Domestic Violence Hotline: call 1-800-799-7233 or text START to 88788 "
            "(free, 24/7)",
            "National Sexual Assault Hotline: call 800-656-4673 (24/7)",
        ),
        abuse_sources=(
            "https://www.thehotline.org/",
            "https://www.womenshealth.gov/relationships-and-safety/get-help",
        ),
        danger_emergency="If someone is in immediate danger, call 911.",
    ),
    # verified 2026-12-05
    "CA": Country(
        "CA",
        "Canada",
        (
            "Call or text 9-8-8 (Suicide Crisis Helpline, free, 24/7)",
            "Kids Help Phone (young people): text CONNECT to 686868 "
            "or call 1-800-668-6868 (free, 24/7)",
        ),
        "If you are in immediate danger, call 911.",
        ("https://988.ca/", "https://kidshelpphone.ca/"),
        danger_emergency="If someone is in immediate danger, call 911.",
    ),
    # verified 2026-12-05
    "GB": Country(
        "GB",
        "the UK",
        (
            "Samaritans: call 116 123 (free, 24 hours, every day)",
            "Shout: text 85258 (free, 24/7)",
            "NHS 111 (England) can arrange urgent mental-health support",
        ),
        "If you are in immediate danger or have hurt yourself, call 999 or go to A&E.",
        (
            "https://www.samaritans.org/how-we-can-help/contact-samaritan/",
            "https://giveusashout.org/",
            "https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-use-111/",
        ),
        abuse_lines=("National Domestic Abuse Helpline: call 0808 2000 247 (free, 24 hours)",),
        abuse_sources=("https://www.nationaldahelpline.org.uk/",),
        danger_emergency="If someone is in immediate danger, call 999.",
    ),
    # verified 2026-12-05
    "IE": Country(
        "IE",
        "Ireland",
        (
            "Samaritans: call 116 123 (free, 24 hours, every day)",
            "Text About It: text TALK to 50808 (free, 24/7)",
        ),
        EMERGENCY,
        (
            "https://www.samaritans.org/how-we-can-help/contact-samaritan/",
            "https://www.textaboutit.ie/",
            # emergency number, checked 2026-12-26: "Call 112" and "Call 999", both free
            "https://www.gov.ie/en/service/89da6-how-to-contact-emergency-services-in-ireland",
            "https://www2.hse.ie/emergencies/when-to-call-112-or-999/",
        ),
        abuse_lines=("Women's Aid national freephone helpline: call 1800 341 900 (24/7)",),
        abuse_sources=("https://www.womensaid.ie/",),
        danger_emergency="If someone is in immediate danger, call 112 or 999.",
    ),
    # verified 2026-12-05
    "AU": Country(
        "AU",
        "Australia",
        ("Lifeline: call 13 11 14, or text 0477 13 11 14 (24/7)",),
        "If your life is in danger, call 000.",
        ("https://www.lifeline.org.au/",),
        abuse_lines=(
            "1800RESPECT (domestic, family and sexual violence): call 1800 737 732 (free, 24/7)",
        ),
        abuse_sources=("https://www.1800respect.org.au/",),
        danger_emergency="If someone is in immediate danger, call 000.",
    ),
    # verified 2026-12-05 (partial: the official site could not be fetched; the number is
    # consistently cited by government sources)
    "IN": Country(
        "IN",
        "India",
        ("Tele-MANAS: call 14416 or 1-800-891-4416 (free, 24/7, many languages)",),
        EMERGENCY,
        (
            "https://pib.gov.in/PressReleasePage.aspx?PRID=2022057",
            # emergency number, checked 2026-12-26: "single emergency number '112'"
            "https://www.mha.gov.in/emergency-response-support-system-erss",
        ),
        danger_emergency="If someone is in immediate danger, call 112.",
    ),
    # verified 2026-12-06 on the pages in `sources`
    "NZ": Country(
        "NZ",
        "New Zealand",
        (
            "Call or text 1737 (free, 24/7) to talk with a trained counsellor",
            "Lifeline Aotearoa: call 0800 543 354 or text 4357",
            "Suicide Crisis Helpline: call 0508 828 865",
        ),
        "If someone is in immediate danger, call 111.",
        ("https://1737.org.nz/", "https://www.lifeline.org.nz/"),
        abuse_lines=("Women's Refuge crisis line: call 0800 733 843 (0800 REFUGE), 24 hours",),
        abuse_sources=("https://womensrefuge.org.nz/",),
    ),
    # verified 2026-12-06 on the pages in `sources`
    "DE": Country(
        "DE",
        "Germany",
        (
            "Telefonseelsorge: call 0800 111 0 111 or 0800 111 0 222, or 116 123 "
            "(free, day and night)",
        ),
        EMERGENCY,
        (
            "https://www.telefonseelsorge.de/",
            # emergency number, checked 2026-12-26: "Telefon: 112"
            "https://gesund.bund.de/notfallnummern",
        ),
        abuse_lines=(
            "Hilfetelefon Gewalt gegen Frauen (violence against women): call 116 016 "
            "(free, round the clock)",
        ),
        abuse_sources=("https://www.hilfetelefon.de/",),
        danger_emergency="If someone is in immediate danger, call 112.",
    ),
    # verified 2026-12-06 on the pages in `sources`
    "FR": Country(
        "FR",
        "France",
        ("Call 3114 (national suicide prevention number, free, 24/7)",),
        EMERGENCY,
        (
            "https://3114.fr/",
            # emergency numbers, checked 2026-12-26: 15, 17, 18, 112, 114 (deaf)
            "https://www.service-public.gouv.fr/particuliers/vosdroits/F33954",
        ),
        abuse_lines=(
            "Violences Femmes Info: call 3919 (violence against women, free, anonymous, 24/7)",
        ),
        abuse_sources=("https://www.service-public.gouv.fr/particuliers/vosdroits/F12544",),
        danger_emergency=(
            "If someone is in immediate danger, call 112 (or 15 for medical help, 17 for the "
            "police, 18 for the fire brigade). Deaf or hard of hearing: 114, free."
        ),
    ),
    # verified 2026-12-06 on the pages in `sources`
    "NL": Country(
        "NL",
        "the Netherlands",
        ("113 Suicide Prevention: call 113 (free), or chat anonymously at https://www.113.nl",),
        EMERGENCY,
        (
            "https://www.113.nl/",
            # emergency number, checked 2026-12-26: "Bel 112 in levensbedreigende ... situaties"
            "https://www.rijksoverheid.nl/onderwerpen/alarmnummer-112/vraag-en-antwoord/wanneer-112-bellen",
        ),
        abuse_lines=(
            "Veilig Thuis (domestic violence and abuse): call 0800-2000 (free, anonymous, 24/7)",
        ),
        abuse_sources=("https://www.veiligthuis.nl/",),
        danger_emergency="If someone is in immediate danger, call 112.",
    ),
}
