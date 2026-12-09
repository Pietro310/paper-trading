
from pydantic import BaseModel, EmailStr

# Rappresenta i dati che il client deve inviarci quando vuole registrare un utente.
class UserCreate(BaseModel):
    email: EmailStr

# Rappresenta i dati che restituiamo al client dopo aver registrato l'utente.
class UserResponse(BaseModel):
    email: EmailStr

# Rappresenta la risposta che invieremo quando qualcuno chiederà se un determinatoutente esiste.
class UserExists(BaseModel):
    exists: bool
