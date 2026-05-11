import sys
import os

sys.path.append(os.getcwd())

from core.database import Database

db = Database()
print("✅ БД створена успішно!")
