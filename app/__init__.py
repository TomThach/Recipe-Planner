from datetime import date, datetime

from flask import Flask, jsonify
from flask.json.provider import DefaultJSONProvider


class JSONProvider(DefaultJSONProvider):
    """Send dates as ISO 8601 ("2026-12-03T14:05:00") instead of Flask's default HTTP-date format.

    DECIMAL quantities keep Flask's default and are sent as strings, e.g. "250.00", so no precision is lost.
    """

    @staticmethod
    def default(o):
        if isinstance(o, (datetime, date)):
            return o.isoformat()
        return DefaultJSONProvider.default(o)


def create_app():
    app = Flask(__name__)
    app.json = JSONProvider(app)

    from app.database import close_db
    from app.errors import register_error_handlers
    app.teardown_appcontext(close_db)
    register_error_handlers(app)

    from app.auth.routes import auth_bp
    from app.api.ingredients import ingredients_bp
    from app.api.meals import meals_bp
    from app.api.pantry import pantry_bp
    from app.api.recipes import recipes_bp
    from app.api.shopping import shopping_bp
    from app.api.users import users_bp

    app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")
    app.register_blueprint(ingredients_bp, url_prefix="/api/v1/ingredients")
    app.register_blueprint(recipes_bp, url_prefix="/api/v1/recipes")
    app.register_blueprint(pantry_bp, url_prefix="/api/v1/pantry")
    app.register_blueprint(meals_bp, url_prefix="/api/v1/meals")
    app.register_blueprint(shopping_bp, url_prefix="/api/v1/shopping-list")
    app.register_blueprint(users_bp, url_prefix="/api/v1/users")

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    return app
