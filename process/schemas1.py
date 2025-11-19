from pydantic import BaseModel , EmailStr
from typing import Optional
from datetime import datetime
from typing import Optional ,List

class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name : Optional[str] = None

class UserOut(BaseModel):
    id: int
    email: EmailStr
    full_name: Optional[str] = None
    
    class config:  
        orm_mode = True

class Token(BaseModel):
    access_token: str
    token_type: str = 'bearer' 

class TokenData(BaseModel):
    email: Optional[str] = None

class IncomingBase(BaseModel):
    seller_name: str
    product_id: str
    product_name: str
    quantity: Optional[int] = None        
    boxes_received: Optional[int] = None
    tablets_per_box: Optional[int] = None
    price: float
    date_of_dispatch: Optional[datetime] = None

class IncomingCreate(IncomingBase): pass

class IncomingOut(IncomingBase):
    id: int
    date_received: Optional[datetime]
    blockchain_hash: Optional[str]
    class Config:
        orm_mode = True

# Sales
class SaleBase(BaseModel):
    product_id: str
    product_name: Optional[str] = None
    quantity_sold: int         
    price: float
    sold_by: Optional[str] = None

class SaleCreate(SaleBase): pass

class SaleOut(SaleBase):
    id: int
    date_sold: Optional[datetime]
    blockchain_hash: Optional[str]
    class Config:
        orm_mode = True

# Inventory
class InventoryBase(BaseModel):
    product_id: str
    product_name: Optional[str] = None
    tablets_per_box: Optional[int] = None

class InventoryCreate(InventoryBase):
    quantity_tablets: Optional[int] = 0

class InventoryOut(InventoryBase):
    id: int
    quantity_tablets: int
    last_updated: Optional[datetime]
    class Config:
        orm_mode = True

# Bulk inventory update
class InventoryUpdateItem(BaseModel):
    product_id: str
    tablets_delta: Optional[int] = None
    boxes_received: Optional[int] = None
    tablets_per_box: Optional[int] = None
    product_name: Optional[str] = None

class InventoryBulkUpdate(BaseModel):
    updates: List[InventoryUpdateItem]

# Ledger output
class LedgerOut(BaseModel):
    block_id: int
    transaction_type: str
    record_reference: int
    data_hash: str
    block_hash: str
    timestamp: Optional[datetime]
    class Config:
        orm_mode = True

class ProductAvailability(BaseModel):
    product_id: str
    product_name: str
    quantity_tablets: int
    tablets_per_box: Optional[int]
    last_updated: Optional[str]
    latest_price: Optional[float]