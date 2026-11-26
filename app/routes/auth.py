import time
from collections import defaultdict
from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_user, logout_user
from ..extensions import db
from ..models import User

auth_bp = Blueprint("auth", __name__)

# Límite simple de intentos fallidos por IP y correo (en memoria; con varios procesos usar Redis).
_FAILS = defaultdict(list)
MAX_FAILS, WINDOW = 5, 600


def _key(email):
    return (request.remote_addr, email)


def _blocked(email):
    now = time.time()
    _FAILS[_key(email)] = [t for t in _FAILS[_key(email)] if now - t < WINDOW]
    return len(_FAILS[_key(email)]) >= MAX_FAILS

@auth_bp.route("/registro", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        apellidos = request.form.get("apellidos", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not nombre or not email or len(password) < 8:
            flash("Completa los datos y usa una contraseña de al menos 8 caracteres.", "error")
        elif User.query.filter_by(email=email).first():
            flash("Ese correo ya está registrado.", "error")
        else:
            user = User(nombre=nombre, apellidos=apellidos, email=email, rol="cliente")
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Tu cuenta fue creada.", "success")
            return redirect(url_for("store.home"))
    return render_template("auth/register.html")

@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if _blocked(email):
            flash("Demasiados intentos. Espera 10 minutos e inténtalo de nuevo.", "error")
            return render_template("auth/login.html"), 429
        user = User.query.filter_by(email=email, activo=True).first()
        if user and user.check_password(password):
            _FAILS.pop(_key(email), None)
            login_user(user)
            return redirect(url_for("admin.dashboard") if user.rol in ("admin", "gerente", "operador", "director") else url_for("store.home"))
        _FAILS[_key(email)].append(time.time())
        flash("Correo o contraseña incorrectos.", "error")
    return render_template("auth/login.html")

@auth_bp.get("/logout")
def logout():
    logout_user()
    return redirect(url_for("store.home"))
