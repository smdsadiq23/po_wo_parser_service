from Crypto.Cipher import AES
from Crypto.Util.Padding import unpad
from app.core.config import settings
from base64 import b64decode
import logging

logger = logging.getLogger(__name__)

# Constants
SECRET_KEY = settings.AES_SECRET_KEY.encode('utf-8')
INIT_VECTOR = settings.AES_INIT_VECTOR.encode('utf-8')

# Ensure key and IV are valid
assert len(SECRET_KEY) == 16, "SECRET_KEY must be 16 bytes"
assert len(INIT_VECTOR) == 16, "INIT_VECTOR must be 16 bytes"

def decrypt_token(encrypted: str) -> str:
    try:
        cipher = AES.new(SECRET_KEY, AES.MODE_CBC, INIT_VECTOR)
        decoded_bytes = b64decode(encrypted)
        decrypted_bytes = cipher.decrypt(decoded_bytes)
        decrypted = unpad(decrypted_bytes, AES.block_size)        
        return decrypted.decode("utf-8")
    except Exception as e:
        logger.warning(f"[decrypt_token] Decryption failed: {e}")
        return None