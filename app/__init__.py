from flask import Flask, render_template, session
from config import Config
from .extensions import db, login_manager, csrf

STAFF_ROLES = ("admin", "gerente", "operador", "director")

def create_app(config_class=Config):
    """Crea y configura la aplicación Flask."""
    app = Flask(__name__)
    app.config.from_object(config_class)
    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("Falta SECRET_KEY en el archivo .env")
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("Falta DATABASE_URL en el archivo .env")

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    from .models import User
    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from .routes.store import store_bp
    from .routes.auth import auth_bp
    from .routes.cart import cart_bp
    from .routes.admin import admin_bp
    from .routes.payments import payments_bp

    app.register_blueprint(store_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(cart_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(payments_bp)

    @app.context_processor
    def inject_helpers():
        cart = session.get("cart", {})
        return {"staff_roles": STAFF_ROLES, "cart_count": sum(int(q) for q in cart.values())}

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500

    return app
