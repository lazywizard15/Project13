import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from uuid import UUID
from typing import List



from fastapi import Body, FastAPI, Depends, HTTPException, status, Request
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

# Relative imports
from .auth.dependencies import get_current_active_user
from .models.calculation import Calculation
from .models.user import User
from .schemas.calculation import CalculationBase, CalculationResponse, CalculationUpdate
# Ensure TokenResponse is imported from where you defined it (likely schemas.user now)
from .schemas.user import UserCreate, UserResponse, UserLogin, UserUpdate, TokenResponse
from .database import Base, get_db, engine
from .core.security import get_password_hash

# 1. SETUP & CONFIG
PYTEST_RUNNING = os.getenv("PYTEST_RUNNING", "0") == "1"

@asynccontextmanager
async def lifespan(app: FastAPI):
    if not PYTEST_RUNNING:
        print("Creating tables...")
        Base.metadata.create_all(bind=engine)
        print("Tables created successfully!")
    yield

# 2. INITIALIZE APP (MUST BE HERE, BEFORE ROUTES)
app = FastAPI(
    title="Calculations API",
    description="API for managing calculations",
    version="1.0.0",
    lifespan=None if PYTEST_RUNNING else lifespan,
)

# 3. STATIC FILES
if not PYTEST_RUNNING:
    app.mount("/static", StaticFiles(directory="static"), name="static")
    templates = Jinja2Templates(directory="templates")
else:
    templates = None

# 4. WEB ROUTES
@app.get("/", response_class=HTMLResponse, tags=["web"])
def read_index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.get("/login", response_class=HTMLResponse, tags=["web"])
def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})

@app.get("/register", response_class=HTMLResponse, tags=["web"])
def register_page(request: Request):
    return templates.TemplateResponse("register.html", {"request": request})

@app.get("/dashboard", response_class=HTMLResponse, tags=["web"])
def dashboard_page(request: Request):
    return templates.TemplateResponse("dashboard.html", {"request": request})

@app.get("/profile", response_class=HTMLResponse, tags=["web"])
def profile_page(request: Request):
    return templates.TemplateResponse("profile.html", {"request": request})

@app.get("/dashboard/view/{calc_id}", response_class=HTMLResponse, tags=["web"])
def view_calculation_page(request: Request, calc_id: str):
    return templates.TemplateResponse("view_calculation.html", {"request": request, "calc_id": calc_id})

@app.get("/dashboard/edit/{calc_id}", response_class=HTMLResponse, tags=["web"])
def edit_calculation_page(request: Request, calc_id: str):
    return templates.TemplateResponse("edit_calculation.html", {"request": request, "calc_id": calc_id})

@app.get("/health", tags=["health"])
def read_health():
    return {"status": "ok"}

# 5. AUTH ROUTES
@app.post("/auth/register", response_model=UserResponse, status_code=201, tags=["auth"])
def register(user_create: UserCreate, db: Session = Depends(get_db)):
    user_data = user_create.dict(exclude={"confirm_password"})
    try:
        user = User.register(db, user_data)
        db.commit()
        db.refresh(user)
        return user
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/auth/login", response_model=TokenResponse, tags=["auth"])
def login_json(user_login: UserLogin, db: Session = Depends(get_db)):
    auth_result = User.authenticate(db, user_login.username, user_login.password)
    if auth_result is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    expires_at = auth_result.get("expires_at")
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    else:
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=15)

    return TokenResponse(
        access_token=auth_result["access_token"],
        refresh_token=auth_result["refresh_token"],
        token_type="bearer",
        expires_at=expires_at,
        user_id=auth_result["user"].id,
        username=auth_result["user"].username,
        email=auth_result["user"].email,
        first_name=auth_result["user"].first_name,
        last_name=auth_result["user"].last_name,
        is_active=auth_result["user"].is_active,
        is_verified=auth_result["user"].is_verified,
    )

@app.put("/auth/profile", response_model=UserResponse, tags=["auth"])
def update_user_profile(
    user_update: UserUpdate,
    current_user: User = Depends(get_current_active_user),
    db: Session = Depends(get_db)
):
    # Query the user directly from the database
    user = db.query(User).filter(User.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    # Update fields if provided
    if user_update.first_name:
        user.first_name = user_update.first_name
    if user_update.last_name:
        user.last_name = user_update.last_name
    if user_update.username and user_update.username != user.username:
        if db.query(User).filter(User.username == user_update.username).first():
            raise HTTPException(status_code=400, detail="Username taken")
        user.username = user_update.username
    if user_update.email and user_update.email != user.email:
        if db.query(User).filter(User.email == user_update.email).first():
            raise HTTPException(status_code=400, detail="Email taken")
        user.email = user_update.email
    
    # Update password - the column is named 'password', not 'hashed_password'
    if user_update.password:
        user.password = get_password_hash(user_update.password)
    
    # Commit and refresh
    db.commit()
    db.refresh(user)
    return user

# 6. CALCULATION ROUTES
@app.post("/calculations", response_model=CalculationResponse, status_code=201, tags=["calculations"])
def create_calculation(
    calculation_data: CalculationBase,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    try:
        new_calc = Calculation.create(
            calculation_type=calculation_data.type,
            user_id=current_user.id,
            inputs=calculation_data.inputs,
        )
        new_calc.result = new_calc.get_result()
        db.add(new_calc)
        db.commit()
        db.refresh(new_calc)
        return new_calc
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))

@app.get("/calculations", response_model=List[CalculationResponse], tags=["calculations"])
def list_calculations(current_user=Depends(get_current_active_user), db: Session = Depends(get_db)):
    return db.query(Calculation).filter(Calculation.user_id == current_user.id).all()

@app.get("/calculations/{calc_id}", response_model=CalculationResponse, tags=["calculations"])
def get_calculation(calc_id: str, current_user=Depends(get_current_active_user), db: Session = Depends(get_db)):
    try:
        calc_uuid = UUID(calc_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID")
    calc = db.query(Calculation).filter(Calculation.id == calc_uuid, Calculation.user_id == current_user.id).first()
    if not calc:
        raise HTTPException(status_code=404, detail="Not found")
    return calc

@app.put("/calculations/{calc_id}", response_model=CalculationResponse, tags=["calculations"])
def update_calculation(
    calc_id: str,
    calc_update: CalculationUpdate,
    current_user=Depends(get_current_active_user),
    db: Session = Depends(get_db),
):
    try:
        calc_uuid = UUID(calc_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID")
    
    calc = db.query(Calculation).filter(Calculation.id == calc_uuid, Calculation.user_id == current_user.id).first()
    if not calc:
        raise HTTPException(status_code=404, detail="Not found")

    if calc_update.inputs is not None:
        calc.inputs = calc_update.inputs
        calc.result = calc.get_result()

    calc.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(calc)
    return calc

@app.delete("/calculations/{calc_id}", status_code=204, tags=["calculations"])
def delete_calculation(calc_id: str, current_user=Depends(get_current_active_user), db: Session = Depends(get_db)):
    try:
        calc_uuid = UUID(calc_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid ID")
    
    calc = db.query(Calculation).filter(Calculation.id == calc_uuid, Calculation.user_id == current_user.id).first()
    if not calc:
        raise HTTPException(status_code=404, detail="Not found")

    db.delete(calc)
    db.commit()
    return None

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8001, log_level="info")
    
    