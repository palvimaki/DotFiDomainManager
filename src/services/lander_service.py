"""
Lander service — content generation and rendering.

generate_content() creates LanderContent rows.
render() returns the HTML string for a given domain.
"""
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.app.db import get_session
from src.app.events import emit
from src.app.models import Domain, LanderContent

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "lander" / "templates"

_jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATES_DIR)),
    autoescape=select_autoescape(["html"]),
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ── Content generation ────────────────────────────────────────────────────────

def _generate_title(sld: str, mode: str) -> str:
    name = sld.capitalize()
    return f"{name}.fi — myynnissä" if mode == "basic" else f"{name}.fi — premium verkkotunnus myynnissä"


def _generate_blurb(sld: str, mode: str) -> str:
    name = sld.capitalize()
    if mode == "rich":
        return (
            f"{name}.fi on laadukas, helposti muistettava verkkotunnus, "
            f"joka sopii erinomaisesti brändin tai yrityksen nimeksi. "
            f"Lyhyt, selkeä ja ammattimainen — täydellinen verkkopresenssin pohja."
        )
    return f"{name}.fi on myynnissä. Jätä tarjouspyyntö alla olevalla lomakkeella."


def generate_content(domain_name: str, mode: str = "basic", price: Optional[int] = None) -> LanderContent:
    sld = domain_name.removesuffix(".fi")

    with get_session() as session:
        domain = session.scalar(select(Domain).where(Domain.name == domain_name))
        if not domain:
            raise ValueError(f"Domain not found: {domain_name}")

        asking_price = price or domain.asking_price_eur

        existing = session.scalar(
            select(LanderContent).where(LanderContent.domain_id == domain.id)
        )
        lc = existing or LanderContent(domain_id=domain.id, generated_at=_now())
        if not existing:
            session.add(lc)

        lc.mode             = mode
        lc.title            = _generate_title(sld, mode)
        lc.h1               = f"{sld}.fi"
        lc.blurb            = _generate_blurb(sld, mode)
        lc.meta_description = f"Osta {sld}.fi — laadukas .fi verkkotunnus myynnissä"
        lc.asking_price_eur = asking_price
        lc.updated_at       = _now()

        # Update domain state
        if domain.lifecycle_state in ("provisioned", "acquired"):
            domain.lifecycle_state = "lander_ready"

        emit(session, "lander_generated",
             domain_name=domain_name,
             domain_id=domain.id,
             payload={"mode": mode, "price": asking_price})

    return lc


# ── Rendering ──────────────────────────────────────────────────────────────────

def render(domain_name: str, session: Session) -> Optional[str]:
    """
    Render lander HTML for domain_name.
    Returns None if domain not found or has no lander content.
    """
    domain = session.scalar(select(Domain).where(Domain.name == domain_name))
    if not domain:
        return None
    lc = domain.lander_content
    if not lc:
        # Fallback: generate basic on the fly (no DB write)
        sld = domain_name.removesuffix(".fi")
        return _render_template("sale_basic.html", {
            "domain":         domain_name,
            "title":          f"{sld}.fi — myynnissä",
            "h1":             f"{sld}.fi",
            "blurb":          f"{sld}.fi on myynnissä.",
            "meta_description": f"Osta {sld}.fi",
            "price_eur":      domain.asking_price_eur,
        })

    template = "sale_rich.html" if lc.mode == "rich" else "sale_basic.html"
    return _render_template(template, {
        "domain":          domain_name,
        "title":           lc.title,
        "h1":              lc.h1,
        "blurb":           lc.blurb,
        "meta_description": lc.meta_description,
        "price_eur":       lc.asking_price_eur or domain.asking_price_eur,
    })


def _render_template(template_name: str, ctx: dict) -> str:
    tmpl = _jinja_env.get_template(template_name)
    return tmpl.render(**ctx)
