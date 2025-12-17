from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel
from typing import Optional
import datetime
import os

app = FastAPI(title="Admia Licensing API", description="Mother API by Gen Software Group")

# Ensure folders exist
os.makedirs("static", exist_ok=True)
os.makedirs("templates", exist_ok=True)

# Static and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# Sessions
SECRET_KEY = os.getenv("SECRET_KEY", "change-this-in-production")
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY)

# Admin credentials
ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "emery")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "admia123")

# Packages: full app access; only devices & cloud differ
packages = {
    "starter": {"price": 150, "devices": 1, "cloud": False},
    "pro": {"price": 250, "devices": 3, "cloud": False},
    "elite": {"price": 300, "devices": "unlimited", "cloud": True}
}

# Demo data
license_requests = [
    {"id": 1, "key": "POS-TEST-0001", "device_id": "DEVICE-ABC", "org": "Gen Mart", "status": "pending"},
    {"id": 2, "key": "POS-TEST-0002", "device_id": "DEVICE-XYZ", "org": "Nkeumah Retail", "status": "pending"},
]
accepted_licenses = []

# --- Pages ---
@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request, "error": None})

@app.post("/login")
def login_action(request: Request, username: str = Form(...), password: str = Form(...)):
    if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
        request.session["user"] = "Emery Nkrumah"
        return RedirectResponse(url="/dashboard", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request, "error": "Invalid credentials"})

@app.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)

@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request):
    user = request.session.get("user")
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    pending = [r for r in license_requests if r["status"] == "pending"]
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "license_requests": pending,
        "accepted_licenses": accepted_licenses,
        "packages": packages
    })

# --- Approve ---
@app.post("/approve")
def approve(
    request: Request,
    id: int = Form(...),
    duration: int = Form(...),
    package: str = Form(...),
    paid: Optional[str] = Form(None),
):
    user = request.session.get("user")
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    if package not in packages:
        raise HTTPException(status_code=400, detail="Invalid package")

    idx = next((i for i, r in enumerate(license_requests) if r["id"] == id and r["status"] == "pending"), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Pending license request not found")

    if paid != "true":
        raise HTTPException(status_code=403, detail="Payment not confirmed")

    target = license_requests.pop(idx)

    valid_from = datetime.date.today()
    valid_to = valid_from + datetime.timedelta(days=duration)
    pkg = packages[package]

    accepted_licenses.append({
        "key": target["key"],
        "device_id": target["device_id"],
        "org": target["org"],
        "valid_from": str(valid_from),
        "valid_to": str(valid_to),
        "duration_days": duration,
        "package": package,
        "price": pkg["price"],
        "devices_allowed": pkg["devices"],
        "cloud_access": pkg["cloud"],
        "approved_by": user
    })

    return RedirectResponse(url="/dashboard", status_code=303)

# --- Cancel ---
@app.post("/cancel")
def cancel(request: Request, key: str = Form(...)):
    user = request.session.get("user")
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    idx = next((i for i, lic in enumerate(accepted_licenses) if lic["key"] == key), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="License not found in accepted list")

    lic = accepted_licenses.pop(idx)

    exists = next((r for r in license_requests if r["key"] == lic["key"] and r["status"] == "pending"), None)
    if not exists:
        new_id = (license_requests[-1]["id"] + 1) if license_requests else 1
        license_requests.append({
            "id": new_id,
            "key": lic["key"],
            "device_id": lic["device_id"],
            "org": lic["org"],
            "status": "pending"
        })

    return RedirectResponse(url="/dashboard", status_code=303)

# --- API: verify ---
class VerifyRequest(BaseModel):
    key: str
    device_id: str

class VerifyResponse(BaseModel):
    status: str
    seats_total: int
    seats_used: int
    valid_from: str
    valid_to: Optional[str] = None
    cloud: bool

@app.post("/api/licenses/verify", response_model=VerifyResponse)
def verify(req: VerifyRequest):
    lic = next((a for a in accepted_licenses if a["key"] == req.key and a["device_id"] == req.device_id), None)
    if not lic:
        raise HTTPException(status_code=404, detail="License not found")
    seats_total = lic["devices_allowed"] if isinstance(lic["devices_allowed"], int) else 999999
    return VerifyResponse(
        status="active",
        seats_total=seats_total,
        seats_used=0,
        valid_from=lic["valid_from"],
        valid_to=lic["valid_to"],
        cloud=lic["cloud_access"]
    )