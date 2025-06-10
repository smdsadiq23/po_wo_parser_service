from sqlalchemy import Column, String
from sqlalchemy.ext.declarative import declarative_base

Base = declarative_base()

class AuthToken(Base):
    __tablename__ = "im_auth_token"
    
    token = Column(String(255), primary_key=True)
    frn_user_id = Column(String(100))
