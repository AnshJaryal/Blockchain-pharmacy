from sqlalchemy import Column ,Integer,String,Numeric , TIMESTAMP
from .database import Base 

class User(Base):
    __tablename__ = "user"

    id = Column(Integer ,primary_key = True , index = True)
    email = Column(String , unique = True , index = True ,nullable = False)
    hashed_password = Column(String , nullable = False)
    full_name = Column(String , nullable = True)

class IncomingGoods(Base):
    __tablename__ = "incoming_goods"
    id = Column(Integer, primary_key=True, index=True)
    seller_name = Column(String, nullable=False)
    product_id = Column(String, index=True)
    product_name = Column(String, nullable=False)
    quantity = Column(Integer, nullable=True)          
    price = Column(Numeric(10, 2), nullable=False)
    date_of_dispatch = Column(TIMESTAMP)
    date_received = Column(TIMESTAMP)
    boxes_received = Column(Integer, nullable=True)
    tablets_per_box = Column(Integer, nullable=True)
    blockchain_hash = Column(String, nullable=True)

class SalesRecord(Base):
    __tablename__ = "sales_records"
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(String, index=True)
    product_name = Column(String, nullable=False)
    quantity_sold = Column(Integer, nullable=False)     
    price = Column(Numeric(10, 2), nullable=False)
    date_sold = Column(TIMESTAMP)
    sold_by = Column(String)
    blockchain_hash = Column(String, nullable=True)

class Inventory(Base):
    __tablename__ = "inventory"
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(String, unique=True, index=True, nullable=False)
    product_name = Column(String, nullable=False)
    quantity_tablets = Column(Integer, default=0, nullable=False)  
    tablets_per_box = Column(Integer, nullable=True)
    last_updated = Column(TIMESTAMP, nullable=True)

class BlockchainLedger(Base):
    __tablename__ = "blockchain_ledger"
    block_id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(TIMESTAMP)
    transaction_type = Column(String)  
    record_reference = Column(Integer)
    data_hash = Column(String)
    previous_hash = Column(String)
    block_hash = Column(String)