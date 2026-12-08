import os

APP_NAME = "StockPulse — Smart Inventory & Replenishment System"
DB_PATH = os.getenv("STOCKPULSE_DB_PATH", "stockpulse.db")
JWT_SECRET = os.getenv("STOCKPULSE_JWT_SECRET", "dev-local-hackathon-secret-key-change-in-ci")
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_MINUTES = int(os.getenv("STOCKPULSE_JWT_EXPIRY_MINUTES", "120"))
