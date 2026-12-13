
from fastapi import FastAPI, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select, update
from app.infra.db import init_db, SessionLocal
from app.domain.models import User, PaymentTicket
from app.core.config import settings
from datetime import datetime, timedelta, timezone

app = FastAPI(title="Таро-Гид — админка")
templates = Jinja2Templates(directory="app/admin/templates")
app.mount("/static", StaticFiles(directory="app/admin/static"), name="static")

def admin_required(request: Request):
    token = request.cookies.get("admin_token")
    if token != settings.admin_panel_token:
        raise HTTPException(status_code=401, detail="Unauthorized")

@app.on_event("startup")
async def startup():
    await init_db()

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.post("/login")
async def login(token: str = Form(...)):
    if token != settings.admin_panel_token:
        raise HTTPException(status_code=403, detail="Bad token")
    resp = RedirectResponse(url="/dashboard", status_code=302)
    resp.set_cookie("admin_token", token, httponly=True)
    return resp

@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    admin_required(request)
    async with SessionLocal() as s:
        users = (await s.execute(select(User))).scalars().all()
        tickets = (await s.execute(select(PaymentTicket))).scalars().all()
    return templates.TemplateResponse("dashboard.html", {"request": request, "users": users, "tickets": tickets})

@app.post("/activate")
async def activate(request: Request, user_id: int = Form(...), plan: str = Form(...)):
    admin_required(request)
    days = 7 if plan=="weekly" else 30
    async with SessionLocal() as s:
        user = (await s.execute(select(User).where(User.id==user_id))).scalar_one_or_none()
        if not user: raise HTTPException(404, "user")
        now = datetime.now(timezone.utc)
        base = user.subscription_end_at if (user.subscription_end_at and user.subscription_end_at>now) else now
        user.subscription_end_at = base + timedelta(days=days)
        await s.commit()
    return RedirectResponse(url="/dashboard", status_code=302)

@app.post("/ticket/approve")
async def ticket_approve(request: Request, ticket_id: int = Form(...), plan: str = Form(...)):
    admin_required(request)
    async with SessionLocal() as s:
        ticket = (await s.execute(select(PaymentTicket).where(PaymentTicket.id==ticket_id))).scalar_one_or_none()
        if not ticket: raise HTTPException(404, "ticket")
        ticket.status = "approved"; ticket.processed_at = datetime.now(timezone.utc); await s.commit()
    # Activate subscription
    return await activate(request, user_id=ticket.user_id, plan=plan)

@app.post("/ticket/reject")
async def ticket_reject(request: Request, ticket_id: int = Form(...)):
    admin_required(request)
    async with SessionLocal() as s:
        ticket = (await s.execute(select(PaymentTicket).where(PaymentTicket.id==ticket_id))).scalar_one_or_none()
        if not ticket: raise HTTPException(404, "ticket")
        ticket.status = "rejected"; ticket.processed_at = datetime.now(timezone.utc); await s.commit()
    return RedirectResponse(url="/dashboard", status_code=302)
