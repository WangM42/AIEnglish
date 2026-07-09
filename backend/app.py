"""Flask 应用工厂：加载配置、注册蓝图、建表、清理超期学习日志、确保默认管理员存在。"""
import logging
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask
from flask_cors import CORS

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

load_dotenv(Path(__file__).resolve().parent / ".env")

from auth import hash_password  # noqa: E402
from config import Config  # noqa: E402
from extensions import db  # noqa: E402
from models import User  # noqa: E402
from routes import api_bp  # noqa: E402


def _ensure_default_admin(app: Flask) -> None:
    """首次启动或部署密钥更换时，确保默认管理员账号与配置一致。"""
    admin_username = app.config["INIT_ADMIN_USERNAME"]
    admin = User.query.filter_by(username=admin_username).first()
    if not admin:
        admin = User(
            username=admin_username,
            password_hash=hash_password(app.config["INIT_ADMIN_PASSWORD"]),
            role="admin",
            full_name=app.config["INIT_ADMIN_NAME"],
        )
        db.session.add(admin)
    else:
        admin.password_hash = hash_password(app.config["INIT_ADMIN_PASSWORD"])
        admin.role = "admin"
        if not admin.full_name:
            admin.full_name = app.config["INIT_ADMIN_NAME"]
    db.session.commit()


_METHOD_OVERRIDE_ALLOWED = {"PATCH", "PUT", "DELETE"}


class _MethodOverrideMiddleware:
    """WSGI 中间件：把带 `X-HTTP-Method-Override` 头的 POST 请求改写成对应方法。

    部分小程序基础库 / 真机环境对 PATCH 等方法支持不稳定，wx.request 会直接
    `request:fail`。前端把这些请求改成 POST 并带 override 头，这里在 Flask
    URL 路由分发前就把 REQUEST_METHOD 还原，避免出现 405。
    """

    def __init__(self, app):
        self.app = app

    def __call__(self, environ, start_response):
        if environ.get("REQUEST_METHOD", "").upper() == "POST":
            override = (
                environ.get("HTTP_X_HTTP_METHOD_OVERRIDE", "") or ""
            ).upper().strip()
            if override in _METHOD_OVERRIDE_ALLOWED:
                environ["REQUEST_METHOD"] = override
        return self.app(environ, start_response)


def create_app() -> Flask:
    """应用工厂：加载配置、注册蓝图、建表、迁移列、清理超期学习日志、确保默认管理员存在。"""
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(app)

    db.init_app(app)
    app.register_blueprint(api_bp)
    app.wsgi_app = _MethodOverrideMiddleware(app.wsgi_app)

    with app.app_context():
        db.create_all()

        from services.learning_service import purge_expired_logs

        purged = purge_expired_logs(retention_days=365)
        if purged:
            app.logger.info("Purged %d learning logs older than 1 year", purged)

        _ensure_default_admin(app)

    return app


if __name__ == "__main__":
    app = create_app()
    app.run(host="0.0.0.0", port=5000, debug=True)
