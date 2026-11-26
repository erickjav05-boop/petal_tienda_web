"""Configuración de Petal. Los secretos se leen del entorno (.env), nunca del código."""
import os
from dotenv import load_dotenv

load_dotenv()

_DEBUG = os.getenv("FLASK_DEBUG", "0") == "1"


class Config:
    DEBUG = _DEBUG
    # En producción SECRET_KEY es obligatoria; solo en desarrollo hay una clave temporal.
    SECRET_KEY = os.getenv("SECRET_KEY") or ("dev-solo-desarrollo" if _DEBUG else None)
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "")
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    UPLOAD_FOLDER = os.path.join(os.path.dirname(__file__), "app", "static", "uploads")
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("COOKIE_SECURE", "0") == "1"

    # Pagos: "demo" (sin cobro real) o "mercadopago" (Checkout Pro).
    PAYMENT_MODE = os.getenv("PAYMENT_MODE", "demo")
    MERCADOPAGO_ACCESS_TOKEN = os.getenv("MERCADOPAGO_ACCESS_TOKEN", "")
    MERCADOPAGO_PUBLIC_KEY = os.getenv("MERCADOPAGO_PUBLIC_KEY", "")
    MERCADOPAGO_SANDBOX = os.getenv("MERCADOPAGO_SANDBOX", "1") == "1"
    PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://127.0.0.1:5000")


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
    PAYMENT_MODE = "demo"
