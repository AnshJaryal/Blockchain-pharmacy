# backend/main.py
import os
import logging
from datetime import timedelta
from dotenv import load_dotenv

from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm, OAuth2PasswordBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional, List

from process.database import get_db, engine, Base
from process import crud, schemas1, auth, models
from process import blockchain, models as mdl

base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
dotenv_path = os.path.join(base_dir, "env", ".env")
load_dotenv(dotenv_path)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="login")

app = FastAPI()
logger = logging.getLogger("uvicorn.error")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
async def on_startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


@app.post("/signup", response_model=schemas1.UserOut, status_code=status.HTTP_201_CREATED)
async def signup(user_in: schemas1.UserCreate, db: AsyncSession = Depends(get_db)):
    user = await crud.create_user(db, user_in)
    return user


@app.post("/login", response_model=schemas1.Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    user = await crud.get_user_by_email(db, form_data.username)
    if not user or not auth.verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token_expires = timedelta(
        minutes=int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    )
    access_token = auth.create_access_token(data={"sub": user.email}, expires_delta=access_token_expires)

    return {"access_token": access_token, "token_type": "bearer"}


async def get_current_user(token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)):
    try:
        payload = auth.decode_access_token(token)
        email: str = payload.get("sub")
        if email is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication credentials")
        token_data = schemas1.TokenData(email=email)
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication credentials")

    user = await crud.get_user_by_email(db, token_data.email)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


@app.get("/me", response_model=schemas1.UserOut)
async def read_me(current_user: models.User = Depends(get_current_user)):
    return current_user


# ---------------- Incoming endpoints ----------------
@app.post("/api/incoming", response_model=schemas1.IncomingOut, status_code=status.HTTP_201_CREATED)
async def add_incoming_goods(payload: schemas1.IncomingCreate, db: AsyncSession = Depends(get_db)):
    """
    Add incoming goods. Uses POST /api/incoming
    """
    try:
        return await crud.add_incoming(db, payload.dict())
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/incoming", response_model=List[schemas1.IncomingOut])
async def view_incoming(db: AsyncSession = Depends(get_db)):
    """
    View all incoming goods. Uses GET /api/incoming
    """
    return await crud.get_all_incoming(db)



@app.post("/api/sales", response_model=schemas1.SaleOut, status_code=status.HTTP_201_CREATED)
async def add_sales_record(payload: schemas1.SaleCreate, db: AsyncSession = Depends(get_db)):
    try:
        return await crud.add_sale(db, payload.dict())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/sales", response_model=List[schemas1.SaleOut])
async def view_sales(db: AsyncSession = Depends(get_db)):
    """
    View all sales. Uses GET /api/sales
    """
    return await crud.get_all_sales(db)


@app.get("/api/inventory", response_model=List[schemas1.InventoryOut])
async def view_inventory(db: AsyncSession = Depends(get_db)):
    return await crud.get_inventory_all(db)


@app.post("/api/inventory/bulk_update", response_model=List[schemas1.InventoryOut])
async def inventory_bulk_update(payload: schemas1.InventoryBulkUpdate, db: AsyncSession = Depends(get_db)):
    try:
        return await crud.bulk_inventory_update(db, payload.updates)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))



@app.get("/api/ledger", response_model=List[schemas1.LedgerOut])
async def view_ledger(db: AsyncSession = Depends(get_db)):
    return await crud.get_ledger(db)


@app.get("/api/verify/{transaction_type}/{record_id}")
async def verify_record(transaction_type: str, record_id: int, db: AsyncSession = Depends(get_db)):
    """
    Verify a specific record by recomputing its hash and comparing to the ledger.
    transaction_type must be one of INCOMING, SALE, INVENTORY_UPDATE, MONTHLY_SALES_SUMMARY
    """
    if transaction_type not in ["INCOMING", "SALE", "INVENTORY_UPDATE", "MONTHLY_SALES_SUMMARY"]:
        raise HTTPException(status_code=400, detail="Invalid Transaction type")

    
    if transaction_type == "INCOMING":
        stmt = select(mdl.IncomingGoods).where(mdl.IncomingGoods.id == record_id)
        res = await db.execute(stmt)
        rec = res.scalars().first()
        if not rec:
            raise HTTPException(status_code=404, detail="Record not found")
        record_data = {
            "seller_name": rec.seller_name,
            "product_id": rec.product_id,
            "product_name": rec.product_name,
            "tablets_added": (rec.boxes_received * rec.tablets_per_box) if (rec.boxes_received and rec.tablets_per_box) else (rec.quantity or 0),
            "price": str(rec.price),
            "date_received": rec.date_received.isoformat() if rec.date_received else None
        }

    # For SALE
    elif transaction_type == "SALE":
        stmt = select(mdl.SalesRecord).where(mdl.SalesRecord.id == record_id)
        res = await db.execute(stmt)
        rec = res.scalars().first()
        if not rec:
            raise HTTPException(status_code=404, detail="Record not found")
        record_data = {
            "product_id": rec.product_id,
            "product_name": rec.product_name,
            "quantity_sold": rec.quantity_sold,
            "price": str(rec.price),
            "date_sold": rec.date_sold.isoformat() if rec.date_sold else None,
            "sold_by": rec.sold_by
        }

    # For INVENTORY_UPDATE
    elif transaction_type == "INVENTORY_UPDATE":
        stmt = select(mdl.Inventory).where(mdl.Inventory.id == record_id)
        res = await db.execute(stmt)
        rec = res.scalars().first()
        if not rec:
            raise HTTPException(status_code=404, detail="Record not found")
        record_data = {
            "product_id": rec.product_id,
            "delta": rec.quantity_tablets,
            "updated": rec.last_updated.isoformat() if rec.last_updated else None
        }

    
    else:
        stmt = select(mdl.BlockchainLedger).where(mdl.BlockchainLedger.transaction_type == "MONTHLY_SALES_SUMMARY").order_by(mdl.BlockchainLedger.block_id.desc())
        res = await db.execute(stmt)
        block = res.scalars().first()
        if not block:
            raise HTTPException(status_code=404, detail="Summary block not found")
        return {"verified": True, "block_hash": block.block_hash, "note": "MONTHLY summaries are stored as a single block; to verify you can compare stored summary hash externally."}

    
    data_hash = blockchain.compute_data_hash(record_data)
    return await blockchain.verify_record(db, record_id, transaction_type, data_hash)



@app.post("/api/admin/trigger_30day_summary")
async def trigger_30day_summary(db: AsyncSession = Depends(get_db)):
    res = await crud.create_monthly_sales_block(db)
    return {
        "status": "ok",
        "block_hash": res["block_hash"],
        "period_start": res["period_start"].isoformat(),
        "period_end": res["period_end"].isoformat(),
    }

@app.get("/api/inventory/search", response_model=schemas1.ProductAvailability)
async def search_inventory(
    product_id: Optional[str] = Query(None, description="Exact product_id to search"),
    q: Optional[str] = Query(None, description="Partial product name to search"),
    db: AsyncSession = Depends(get_db),
):
    """
    Returns inventory availability for a product (quantity and latest incoming price).
    Provide either `product_id` (preferred) or `q` (partial product_name).
    """
    if not product_id and not q:
        raise HTTPException(status_code=400, detail="Provide product_id or q (product name)")

    try:
        result = await crud.get_product_availability(db, product_id=product_id, product_name=q)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    if not result:
        raise HTTPException(status_code=404, detail="Product not found in inventory")

    return result
