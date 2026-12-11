"""Страницы личного кабинета: вход, выход и сводка по финансам."""
import logging
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

from authlib.integrations.base_client.errors import OAuthError
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app import bank, cache, finance, sessions
from app.config import settings
from app.oidc import oauth

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s")
log = logging.getLogger("finance.web")

BASE_DIR = Path(__file__).parent

app = FastAPI(title="Мои финансы")
# В cookie только номер сессии, токены хранятся в Redis
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.web_session_secret,
    session_cookie="finance_session",
    same_site="lax",
    https_only=False, # на стенде http; в промышленной системе должно быть True
    max_age=None,
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


def rub(kopecks: int) -> str:
    """-123456 -> '−1 234,56 ₽'"""
    sign = "−" if kopecks < 0 else ""
    text = f"{abs(kopecks) / 100:,.2f}".replace(",", " ").replace(".", ",")
    return f"{sign}{text} ₽"


def short_date(iso: str) -> str:
    """'2026-12-05' -> '05.12'"""
    return f"{iso[8:10]}.{iso[5:7]}"


templates.env.filters["rub"] = rub
templates.env.filters["short_date"] = short_date


async def get_user(request: Request) -> dict | None:
    """Пользователь из сессии или None."""
    sid = request.session.get("sid")
    return await sessions.load(sid) if sid else None


def error_page(request: Request, title: str, message: str, status: int):
    context = {"user": None, "title": title, "message": message}
    return templates.TemplateResponse(request, "error.html", context, status_code=status)


@app.get("/")
async def index(request: Request):
    user = await get_user(request)
    if user:
        return RedirectResponse("/dashboard", status_code=303)
    return templates.TemplateResponse(request, "index.html", {"user": None})


@app.get("/login")
async def login(request: Request):
    return await oauth.keycloak.authorize_redirect(request, settings.redirect_uri)


@app.get("/callback")
async def callback(request: Request):
    try:
        token = await oauth.keycloak.authorize_access_token(request)
    except OAuthError as exc:
        message = f"Сервис авторизации вернул ошибку: {exc.error}."
        return error_page(request, "Вход не выполнен", message, 400)

    claims = token.get("userinfo") or {}
    user = {
        "user_id": claims["sub"],
        "name": claims.get("name") or claims.get("preferred_username", ""),
        "access_token": token["access_token"],
        "id_token": token["id_token"],
    }
    sid = await sessions.create(user, ttl=int(token.get("expires_in", 300)))
    request.session.clear()
    request.session["sid"] = sid
    return RedirectResponse("/dashboard", status_code=303)


@app.post("/logout")
async def logout(request: Request):
    sid = request.session.get("sid")
    user = await sessions.load(sid) if sid else None
    if sid:
        await sessions.delete(sid)
    request.session.clear()

    # Без выхода из Keycloak следующий вход пройдёт без пароля
    metadata = await oauth.keycloak.load_server_metadata()
    params = {
        "client_id": settings.client_id,
        "post_logout_redirect_uri": settings.web_base_url + "/",
    }
    if user:
        params["id_token_hint"] = user["id_token"]
    url = f"{metadata['end_session_endpoint']}?{urlencode(params)}"
    return RedirectResponse(url, status_code=303)


@app.get("/dashboard")
async def dashboard(request: Request, month: str | None = None):
    user = await get_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)

    period = finance.month_range(month, date.today())
    started = time.perf_counter()
    try:
        overview, source = await finance.get_overview(user, period)
    except bank.TokenRejected:
        # Токен истёк: сбрасываем сессию и входим заново
        await sessions.delete(request.session.pop("sid"))
        return RedirectResponse("/login", status_code=303)
    except bank.BankUnavailable:
        message = "Не удалось получить данные. Попробуйте позже."
        return error_page(request, "Банк недоступен", message, 502)
    elapsed_ms = round((time.perf_counter() - started) * 1000)

    log.info(
        "dashboard user=%s month=%s source=%s time=%d ms",
        user["user_id"], period["key"], source, elapsed_ms,
    )
    context = {
        "user": user,
        "period": period,
        "overview": overview,
        "source": source,
        "elapsed_ms": elapsed_ms,
    }
    return templates.TemplateResponse(request, "dashboard.html", context)


@app.post("/refresh")
async def refresh(request: Request, month: str | None = None):
    """Сбрасывает кеш пользователя за выбранный месяц."""
    user = await get_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    period = finance.month_range(month, date.today())
    await cache.forget(cache.make_key(user["user_id"], period["key"]))
    return RedirectResponse(f"/dashboard?month={period['key']}", status_code=303)


@app.get("/health")
async def health():
    return {"status": "ok"}