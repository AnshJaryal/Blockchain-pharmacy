import hashlib
import json
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import select, and_
from .models import BlockchainLedger

async def get_last_block(db: AsyncSession):
    result = await db.execute(select(BlockchainLedger).order_by(BlockchainLedger.block_id.desc()))
    return result.scalars().first()

def compute_data_hash(data: dict):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()

async def add_block(db: AsyncSession, transaction_type: str, record_id: int, data_hash: str):
    last_block = await get_last_block(db)
    prev_hash = last_block.block_hash if last_block else "0" * 64

    raw = f"{transaction_type}|{record_id}|{data_hash}|{prev_hash}|{datetime.utcnow().isoformat()}"
    block_hash = hashlib.sha256(raw.encode()).hexdigest()

    new_block = BlockchainLedger(
        timestamp=datetime.utcnow(),
        transaction_type=transaction_type,
        record_reference=record_id,
        data_hash=data_hash,
        previous_hash=prev_hash,
        block_hash=block_hash,
    )
    db.add(new_block)
    await db.commit()
    await db.refresh(new_block)
    return block_hash

async def verify_record(db: AsyncSession, record_id: int, transaction_type: str, current_hash: str):
    stmt = select(BlockchainLedger).where(
        and_(BlockchainLedger.record_reference == record_id,
             BlockchainLedger.transaction_type == transaction_type)
    )
    result = await db.execute(stmt)
    block = result.scalars().first()
    if not block:
        return {"verified": False, "reason": "No block found"}
    return {"verified": block.data_hash == current_hash, "block_hash": block.block_hash}
