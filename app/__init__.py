from flask import Flask, jsonify

def create_app():
    app = Flask(__name__)

    from app.auth.routes import auth_bp
    app.register_blueprint(auth_bp, url_prefix="/api/v1/auth")

    @app.get("/health")
    def health():
        return jsonify(status="ok")

    return app