import json
from sqlalchemy.future import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from . import models, auth
from .schemas1 import UserCreate
from fastapi import HTTPException, status
from datetime import timedelta,datetime
from sqlalchemy import func, and_, select as sql_select,desc
from . import blockchain , models
from typing import Optional


async def get_user_by_email(db: AsyncSession, email: str):
    q = sql_select(models.User).where(models.User.email == email)
    result = await db.execute(q)
    return result.scalars().first()

async def create_user(db: AsyncSession, user_in: UserCreate):
    hashed = auth.get_password_hash(user_in.password)
    user = models.User(
        email=user_in.email,
        hashed_password=hashed,
        full_name=user_in.full_name
    )
    db.add(user)
    try:
        await db.commit()
        await db.refresh(user)
        return user
    except IntegrityError:
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Email already registered")

async def get_inventory_by_product(db: AsyncSession , product_id: str):
    stmt = sql_select(models.inventory).where(models.Inventory.product_id == product_id)
    res = await db.execute(stmt)
    return res.scalars().first()

async def create_or_update_inventory(db: AsyncSession , product_id: str,product_name :str = None,tablets_delta:int = 0 , tablets_per_box : int = None):

    async with db.begin():
        inv = await get_inventory_by_product(db,product_id)
        if not inv:
            inv = models.Inventory(
                product_id=product_id,
                product_name = product_name or product_id,
                qunatity_tablets = max(0,tablets_delta),
                tablets_per_box = tablets_per_box,
                last_updated = datetime.utcnow()
            )
            db.add(inv)
            await db.flush()

        else:
            stmt = sql_select(models.Inventory).where(models.Inventory.product_id == product_id).with_for_update()
            await db.execute(stmt)
            if tablets_per_box is not None:
                inv.tablets_per_box = tablets_per_box
            inv.quantity_tablets = max(0,inv.quantity_tablets + tablets_delta)
            inv.last_updated = datetime.utcnow()
            db.add(inv)
            await db.flush()
    return inv

async def add_incoming(db: AsyncSession,data:dict):
    boxes = data.get("boxes_recieved")
    tpb = data.get("tablets_per_box")
    tablets_added = 0
    if boxes and tpb:
        tablets_added+ int(boxes)*int(tpb)
    elif data.get('quantity') is not None:
        tablets_added = int(data['quantity'])

    item = models.IncomingGoods(
        seller_name = data['seller_name'],
        product_id = data["product_id"],
        product_name = data["product_name"],
        quantity = data.get["quantity"],
        price = data.get['price'],
        date_of_dispatch=data.get('date_of_dispatch'),
        date_recieved = datetime.utcnow(),
        boxes_recieved=boxes,
        tablets_per_box = tpb,
    )
    db.add(item)
    await db.commit()
    await db.refresh()

    record_data = {
        "seller_name": item.seller_name,
        "product_id": item.product,
        "tablets_added": tablets_added,
        "price":str(item.price),
        "date_received":item.date_recieved.isoformat()
    }
    data_hash = blockchain.compute_data_hash(record_data)
    block_hash = await blockchain.add_block(db,"INCOMING",item.id,data_hash)

    item.blockchain_hash = block_hash
    await db.commit()

    await create_or_update_inventory(db,item.product_id,item.product_name, tablet_delta = tablets_added,tablets_per_box = tpb)
    return item

async def get_all_incoming(db: AsyncSession):
    stmt = select(models.IncomingGoods)
    res = await db.execute(stmt)
    return res.scalars().all()

async def add_sales(db: AsyncSession, data:dict):
    product_id = data['product_id']
    qty = int(data('quantity_sold'))
    async with db.begin():
        inv = await get_inventory_by_product(db,product_id)
        if not inv in inv.quantity_tablets < qty:
            raise ValueError("Insufficient stock")
        
        stmt = sql_select(models.Inventory).where(models.Inventory.product_id == product_id).with_for_update()
        await db.execute(stmt)
        inv.quantity_tablets = inv.quantity_tablets - qty
        inv.last_updated = datetime.utcno()
        db.add(inv)
        await db.flush()

        sale = models.SalesRecord(
            product_id = product_id,
            product_name = data.get('product_name') or inv.product_name,
            quantity_sold = qty,
     
     
     
               price = data.get('price'),
            date_sold = datetime.utcnow(),
            sold_by = data.get("sold_by"),

        )
        db.add(sale)
        await(db.flush)
        sale_id = sale.id

        record_data= {
            "product_id": sale.product_id,
            "product_name": sale.product_name,
            "quantity_sold":sale.quantity_sold,
            "price":str(sale.price),
            "date_sold": sale.date_sold.isoformat(),
            "sold_by":sale.sold_by
        }
        data_hash = blockchain.compute_data_hash(record_data)
        block_hash = await blockchain.add_block(db,"SALE",sale_id,data_hash)

        sale.blockchain_hash = block_hash
        await db.commit()
        await db.refresh()
    return sale

async def get_all_sales(db:AsyncSession):
    stmt = select(models.SalesRecord)
    res = await db.execute(stmt)
    return res.scalars().all()

async def get_inventory_all(db: AsyncSession):
    stmt = select(models.Inventory)
    res = await(db.execute(stmt))
    return res.scalars.all()

async def bulk_inventory_update(db:AsyncSession,updates:list):
    results = []
    async with db.begin():
        for u in updates:
            delta = 0
            if u.get("boxes_recieved") and u.get("tablets_per_box"):
                delta = int(u['boxes_recieved']*int(u['tablets_per_box']))
            elif u.get("tablets_delta") is not None:
                delta  = int(u["tablets_delta"])
            inv = await create_or_update_inventory(db,u['product_id'],u.get('product_name'),tablets_delta = delta,tablets_per_box = u.get('tablets_per_box'))
            record_data= {"product_id":inv.product_id,"delta":delta,"updated":inv.last_updated.isoformat()}
            data_hash = blockchain.compute_data_hash(record_data)
            await blockchain.add_block(db,"INVENTORY_UPDATE",inv.id,data_hash)
            results.append(inv)
    return results
async def get_ledger(db:AsyncSession):
    stmt = select(models.BlockchainLedger).order_by(models.BlockchainLedger.block_id.desc())
    res = await db.execute(stmt)
    return res.scalars()/all()

async def _compute_30day_range(now: datetime):
    end = now
    start = now-timedelta(day=30)

    return start,end

async def compute_30day_sales_summary(db:AsyncSession,target_start:datetime):
    now = datetime.utcnow()
    if target_start is None or target_end is None:
        target_start,target_end = await _compute_30day_range(now)
    
    stmt = select(
        models.SalesRecord.product_id,
        models.SalesRecord.product_name,
        func.sum(models.SalesRecord.quantity_sold).label("total_tablets_sold"),
        func.sum(models.SalesRecord.quantity_sold * models.SalesRecord.price).label("total_revenue"),
    ).where(
        and_(models.SalesRecord.date_sold >= target_start, models.SalesRecord.date_sold <= target_end)
    ).group_by(models.SalesRecord.product_id, models.SalesRecord.product_name)

    res = await db.execute(stmt)
    rows = res.all()

    summary_list =[]
    total_tablets = 0
    total_revenue = 09.0
    for r in rows:
        pid = r[0]
        pname = r[1]
        tablets = int [r[2] or 0]
        revenue = float(r[3] or 0.0)
        summary_list.append({
            'product_id':pid,
            'product_name ': pname,
            "total_tablets_sold":tablets,
            "total_revenue":round(revenue,2)
        })
        total_tablets += tablets
        total_revenue += revenue

    monthly_summary = {
        'period_start': target_start.isoformat(),
        "period_end": target_end.isoformat(),
        'total_products': len(summary_list),
        'total_tablets_sold': total_tablets,
        'total_revenue': round(total_revenue,2),
        'per_product':summary_list,
    }
    return monthly_summary,(target_start,target_end)

async def create_monthly_sales_block(db: AsyncSession, start_dt: datetime | None = None, end_dt: datetime | None = None):
    monthly_summary, (s, e) = await compute_30day_sales_summary(db, start_dt, end_dt)
    summary_json = json.dumps(monthly_summary, sort_keys=True, separators=(",", ":"))
    data_hash = blockchain.compute_data_hash({"monthly_summary": summary_json})
    block_hash = await blockchain.add_block(db, "MONTHLY_SALES_SUMMARY", 0, data_hash)
    return {"block_hash": block_hash, "monthly_summary": monthly_summary, "period_start": s, "period_end": e}

async def get_inventory_row(db: AsyncSession, product_id: Optional[str] = None, product_name: Optional[str] = None):
    """
    Return the inventory row matching product_id or (case-insensitive) product_name.
    """
    if product_id:
        stmt = select(models.Inventory).where(models.Inventory.product_id == product_id)
    elif product_name:
        # case-insensitive substring match
        stmt = select(models.Inventory).where(models.Inventory.product_name.ilike(f"%{product_name}%"))
    else:
        return None
    res = await db.execute(stmt)
    return res.scalars().first()

async def get_latest_price_for_product(db: AsyncSession, product_id: str):
    """
    Return latest price (from incoming_goods) for a product_id or None if not found.
    Uses date_received descending as 'latest'.
    """
    stmt = (
        select(models.IncomingGoods.price)
        .where(models.IncomingGoods.product_id == product_id)
        .order_by(desc(models.IncomingGoods.date_received))
        .limit(1)
    )
    res = await db.execute(stmt)
    row = res.scalars().first()
    return float(row) if row is not None else None

async def get_product_availability(db: AsyncSession, product_id: Optional[str] = None, product_name: Optional[str] = None):
    """
    Returns a dict with inventory + latest price.
    """
    inv = await get_inventory_row(db, product_id=product_id, product_name=product_name)
    if not inv:
        return None

    price = await get_latest_price_for_product(db, inv.product_id)
    return {
        "product_id": inv.product_id,
        "product_name": inv.product_name,
        "quantity_tablets": inv.quantity_tablets,
        "tablets_per_box": inv.tablets_per_box,
        "last_updated": inv.last_updated.isoformat() if inv.last_updated else None,
        "latest_price": price
    }