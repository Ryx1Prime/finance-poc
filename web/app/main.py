from datetime import date
from pathlib import Path
from urllib.parse import urlencode

from authlib.integrations.base_client.errors import OAuthError
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app import bank, finance, sessions
from app.config import settings
from app.oidc import oauth

BASE_DIR = Path(__file__).parent

app = FastAPI(title="Мои финансы")
# В cookie лежит только случайный номер сессии, сами токены хранятся в Redis
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.web_session_secret,
    session_cookie="finance_session",
    same_site="lax",
    https_only=False,  # стенд работает по http; в промышленной системе здесь True
    max_age=None,      # cookie живёт до закрытия браузера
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
    """Данные вошедшего пользователя из Redis или None, если он не вошёл."""
    sid = request.session.get("sid")
    return await sessions.load(sid) if sid else None


def error_page(request: Request, title: str, message: str, status: int):
    return templates.TemplateResponse(
        request, "error.html", {"user": None, "title": title, "message": message}, status_code=status
    )


@app.get("/")
async def index(request: Request):
    user = await get_user(request)
    if user:
        return RedirectResponse("/dashboard", status_code=303)
    return templates.TemplateResponse(request, "index.html", {"user": None})


@app.get("/login")
async def login(request: Request):
    # Отправляем браузер на страницу входа Keycloak
    return await oauth.keycloak.authorize_redirect(request, settings.redirect_uri)


@app.get("/callback")
async def callback(request: Request):
    try:
        # Меняем одноразовый code на токены: запрос идёт от сервера к Keycloak
        token = await oauth.keycloak.authorize_access_token(request)
    except OAuthError as exc:
        return error_page(request, "Вход не выполнен", f"Сервис авторизации вернул ошибку: {exc.error}.", 400)

    claims = token.get("userinfo") or {}
    user = {
        "user_id": claims["sub"],
        "name": claims.get("name") or claims.get("preferred_username", ""),
        "access_token": token["access_token"],
        "id_token": token["id_token"],
    }
    # Сессия живёт столько же, сколько access-токен
    sid = await sessions.create(user, ttl=int(token.get("expires_in", 300)))
    request.session.clear()  # новый вход, новый номер сессии
    request.session["sid"] = sid
    return RedirectResponse("/dashboard", status_code=303)


@app.post("/logout")
async def logout(request: Request):
    sid = request.session.get("sid")
    user = await sessions.load(sid) if sid else None
    if sid:
        await sessions.delete(sid)
    request.session.clear()

    # Завершаем сессию и в Keycloak, иначе следующий вход пройдёт без пароля
    metadata = await oauth.keycloak.load_server_metadata()
    params = {
        "client_id": settings.client_id,
        "post_logout_redirect_uri": settings.web_base_url + "/",
    }
    if user:
        params["id_token_hint"] = user["id_token"]
    return RedirectResponse(f"{metadata['end_session_endpoint']}?{urlencode(params)}", status_code=303)


@app.get("/dashboard")
async def dashboard(request: Request, month: str | None = None):
    user = await get_user(request)
    if user is None:
        return RedirectResponse("/login", status_code=303)

    period = finance.month_range(month, date.today())
    try:
        overview = await finance.build_overview(user["access_token"], period["first"], period["last"])
    except bank.TokenRejected:
        # Токен истёк: сбрасываем сессию и входим заново (Keycloak помнит пользователя)
        await sessions.delete(request.session.pop("sid"))
        return RedirectResponse("/login", status_code=303)
    except bank.BankUnavailable:
        return error_page(request, "Банк недоступен", "Не удалось получить данные. Попробуйте позже.", 502)

    return templates.TemplateResponse(
        request, "dashboard.html", {"user": user, "period": period, "overview": overview}
    )


@app.get("/health")
async def health():
    return {"status": "ok"}