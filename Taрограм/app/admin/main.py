from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import (
    CSRF_COOKIE,
    CSRF_FORM_FIELD,
    SESSION_COOKIE,
    cookie_kwargs,
    create_session_value,
    new_csrf_token,
    verify_csrf,
    verify_session_value,
)
from app.domain.media import STATIC_ROOT, ZODIAC_CODES, asset_inventory, resolve_rel
from app.domain.models import CompatibilityText, PaymentTicket, TarotCard, User
from app.domain.seed_loader import SEEDS, load_compatibility, load_tarot_cards, seed_all
from app.domain.services.stats_service import gather_admin_stats
from app.domain.services.subscription_service import plan_delta_days
from app.infra.db import SessionLocal, init_db

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("app.admin")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
STATIC_ROOT.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Таро-Гид — админка")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.mount("/assets", StaticFiles(directory=str(STATIC_ROOT)), name="assets")


def require_admin(request: Request) -> None:
    if not verify_session_value(request.cookies.get(SESSION_COOKIE)):
        raise HTTPException(status_code=401, detail="Unauthorized")


def require_csrf(request: Request, csrf_token: str = Form(...)) -> None:
    if not verify_csrf(request.cookies.get(CSRF_COOKIE), csrf_token):
        raise HTTPException(status_code=403, detail="CSRF validation failed")


def _issue_auth_cookies(resp: RedirectResponse | HTMLResponse, csrf: str | None = None) -> None:
    csrf = csrf or new_csrf_token()
    resp.set_cookie(SESSION_COOKIE, create_session_value(), **cookie_kwargs())
    # CSRF cookie readable by same-site form posts; value also embedded in forms.
    csrf_kwargs = cookie_kwargs()
    csrf_kwargs["httponly"] = False
    resp.set_cookie(CSRF_COOKIE, csrf, **csrf_kwargs)


@app.on_event("startup")
async def startup() -> None:
    await init_db()
    if settings.seed_on_startup:
        counts = await seed_all()
        logger.info("Seeded content on startup: %s", counts)


@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    if verify_session_value(request.cookies.get(SESSION_COOKIE)):
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request})


@app.post("/login")
async def login(token: str = Form(...)):
    if token != settings.admin_panel_token:
        raise HTTPException(status_code=403, detail="Bad token")
    resp = RedirectResponse(url="/dashboard", status_code=302)
    _issue_auth_cookies(resp)
    return resp


@app.post("/logout")
async def logout(
    request: Request,
    _: None = Depends(require_admin),
    __: None = Depends(require_csrf),
):
    resp = RedirectResponse(url="/", status_code=302)
    resp.delete_cookie(SESSION_COOKIE, path="/")
    resp.delete_cookie(CSRF_COOKIE, path="/")
    return resp


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, _: None = Depends(require_admin)):
    csrf = request.cookies.get(CSRF_COOKIE) or new_csrf_token()
    async with SessionLocal() as session:
        users = (await session.execute(select(User).order_by(User.id))).scalars().all()
        tickets = (
            await session.execute(select(PaymentTicket).order_by(PaymentTicket.id.desc()))
        ).scalars().all()
        tarot_count = (
            await session.execute(select(func.count()).select_from(TarotCard))
        ).scalar_one()
        compat_count = (
            await session.execute(select(func.count()).select_from(CompatibilityText))
        ).scalar_one()
        tarot_preview = (
            await session.execute(select(TarotCard).order_by(TarotCard.id).limit(24))
        ).scalars().all()
        stats = await gather_admin_stats(session)
    inventory = asset_inventory()
    preview_cards = [
        {
            "id": card.id,
            "name": card.name,
            "url": f"/assets/{card.image_url}"
            if card.image_url and resolve_rel(card.image_url)
            else None,
        }
        for card in tarot_preview
    ]
    preview_zodiac = [
        {"code": code, "url": f"/assets/zodiac/{code}.jpg"}
        for code in ZODIAC_CODES
        if resolve_rel(f"zodiac/{code}.jpg")
    ]
    banner_url = (
        "/assets/banners/start.jpg" if resolve_rel("banners/start.jpg") else None
    )
    resp = templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "users": users,
            "tickets": tickets,
            "stats": stats,
            "csrf_token": csrf,
            "csrf_field": CSRF_FORM_FIELD,
            "tarot_count": tarot_count,
            "compat_count": compat_count,
            "seeds_dir": str(SEEDS),
            "asset_inventory": inventory,
            "preview_cards": preview_cards,
            "preview_zodiac": preview_zodiac,
            "banner_url": banner_url,
        },
    )
    if not request.cookies.get(CSRF_COOKIE):
        _issue_auth_cookies(resp, csrf=csrf)
    return resp


@app.post("/activate")
async def activate(
    request: Request,
    user_id: int = Form(...),
    plan: str = Form(...),
    _: None = Depends(require_admin),
    __: None = Depends(require_csrf),
):
    days = plan_delta_days(plan)
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if not user:
            raise HTTPException(404, "user")
        now = datetime.now(timezone.utc)
        base = (
            user.subscription_end_at
            if (user.subscription_end_at and user.subscription_end_at > now)
            else now
        )
        if base.tzinfo is None:
            base = base.replace(tzinfo=timezone.utc)
        user.subscription_end_at = base + timedelta(days=days)
        await session.commit()
    return RedirectResponse(url="/dashboard", status_code=302)


@app.post("/ticket/approve")
async def ticket_approve(
    request: Request,
    ticket_id: int = Form(...),
    plan: str = Form(...),
    _: None = Depends(require_admin),
    __: None = Depends(require_csrf),
):
    async with SessionLocal() as session:
        ticket = (
            await session.execute(select(PaymentTicket).where(PaymentTicket.id == ticket_id))
        ).scalar_one_or_none()
        if not ticket:
            raise HTTPException(404, "ticket")
        ticket.status = "approved"
        ticket.plan = plan
        ticket.processed_at = datetime.now(timezone.utc)
        user_id = ticket.user_id
        await session.commit()

    # Reuse activate logic with CSRF already validated
    days = plan_delta_days(plan)
    async with SessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if not user:
            raise HTTPException(404, "user")
        now = datetime.now(timezone.utc)
        base = (
            user.subscription_end_at
            if (user.subscription_end_at and user.subscription_end_at > now)
            else now
        )
        if base.tzinfo is None:
            base = base.replace(tzinfo=timezone.utc)
        user.subscription_end_at = base + timedelta(days=days)
        await session.commit()
    return RedirectResponse(url="/dashboard", status_code=302)


@app.post("/ticket/reject")
async def ticket_reject(
    request: Request,
    ticket_id: int = Form(...),
    _: None = Depends(require_admin),
    __: None = Depends(require_csrf),
):
    async with SessionLocal() as session:
        ticket = (
            await session.execute(select(PaymentTicket).where(PaymentTicket.id == ticket_id))
        ).scalar_one_or_none()
        if not ticket:
            raise HTTPException(404, "ticket")
        ticket.status = "rejected"
        ticket.processed_at = datetime.now(timezone.utc)
        await session.commit()
    return RedirectResponse(url="/dashboard", status_code=302)


@app.post("/content/load-defaults")
async def content_load_defaults(
    request: Request,
    _: None = Depends(require_admin),
    __: None = Depends(require_csrf),
):
    counts = await seed_all(replace=True)
    logger.info("Loaded default seeds: %s", counts)
    return RedirectResponse(url="/dashboard", status_code=302)


@app.post("/content/upload-tarot")
async def content_upload_tarot(
    request: Request,
    file: UploadFile = File(...),
    _: None = Depends(require_admin),
    __: None = Depends(require_csrf),
):
    suffix = Path(file.filename or "upload.json").suffix.lower()
    if suffix not in {".json", ".csv"}:
        raise HTTPException(400, "Only .json or .csv supported")
    tmp = STATIC_DIR / f"_upload_tarot{suffix}"
    tmp.write_bytes(await file.read())
    try:
        await load_tarot_cards(tmp, replace=True)
    finally:
        tmp.unlink(missing_ok=True)
    return RedirectResponse(url="/dashboard", status_code=302)


@app.post("/content/upload-compat")
async def content_upload_compat(
    request: Request,
    file: UploadFile = File(...),
    _: None = Depends(require_admin),
    __: None = Depends(require_csrf),
):
    suffix = Path(file.filename or "upload.json").suffix.lower()
    if suffix not in {".json", ".csv"}:
        raise HTTPException(400, "Only .json or .csv supported")
    tmp = STATIC_DIR / f"_upload_compat{suffix}"
    tmp.write_bytes(await file.read())
    try:
        await load_compatibility(tmp, replace=True)
    finally:
        tmp.unlink(missing_ok=True)
    return RedirectResponse(url="/dashboard", status_code=302)
