from fastapi import Request, HTTPException, Depends
from jose import jwt, ExpiredSignatureError
from sqlalchemy.orm import Session
from app.models.im_auth_token import AuthToken
from app.auth.encryption import decrypt_token
from app.core.mysql_database import get_mysql_db 
from app.core.config import settings

JWT_SECRET =  settings.JWT_SECRET

def get_current_user(request: Request, db: Session = Depends(get_mysql_db)):
    auth_token = None

    # 1. Try cookie
    if "authToken" in request.cookies:
        auth_token = request.cookies.get("authToken")
    
    # 2. Fallback to header
    if not auth_token:
        auth_token = request.headers.get("Authorization")

    if not auth_token:
        raise HTTPException(status_code=401, detail="Token missing")

    # 3. Decrypt
    decrypted = decrypt_token(auth_token)
    print(f"[DEBUG] Decrypted token = {decrypted}")
    if not decrypted:
        raise HTTPException(status_code=401, detail="Token decryption failed")

    # 4. Decode JWT and extract userId
    try:
        # payload = jwt.decode(decrypted, JWT_SECRET, algorithms=["HS256"])
        # print("[DEBUG] JWT payload =", payload)
        payload = jwt.decode(decrypted, JWT_SECRET, algorithms=["HS256"], options={"verify_signature": False})
        print("[DEBUG] JWT payload =", payload)        
        user_id = payload.get("userId")
    except ExpiredSignatureError:
        print("[DEBUG] Token expired")
        raise HTTPException(status_code=401, detail="Token expired")
    except Exception as e:
        print(f"[DEBUG] JWT decode failed: {e}")
        raise HTTPException(status_code=401, detail="Invalid token")

    # 5. Validate in DB
    auth_entry = db.query(AuthToken).filter_by(token=auth_token, frn_user_id=user_id).first()
    if not auth_entry:
        raise HTTPException(status_code=401, detail="Token not valid in DB")

    return user_id  # Or return a richer user object if available
