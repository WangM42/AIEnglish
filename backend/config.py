"""从环境变量加载的 Flask 配置：数据库、DeepSeek / OpenAI / 百度云 密钥，初始管理员凭据等。"""
import os


def _clean_key(val: str) -> str:
    """去除空格与首尾包裹的引号，容忍 .env 中写成 "sk-..." 的情况。"""
    if not val:
        return ""
    v = val.strip()
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        v = v[1:-1]
    return v.strip()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    mysql_host = os.getenv("MYSQL_HOST", "127.0.0.1")
    mysql_port = os.getenv("MYSQL_PORT", "3306")
    mysql_user = os.getenv("MYSQL_USER", "root")
    mysql_password = os.getenv("MYSQL_PASSWORD", "123456")
    mysql_db = os.getenv("MYSQL_DB", "ai_english")

    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{mysql_user}:{mysql_password}@{mysql_host}:{mysql_port}/{mysql_db}"
        "?charset=utf8mb4"
    )

    OPENAI_API_BASE = os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")
    OPENAI_API_KEY = _clean_key(os.getenv("OPENAI_API_KEY", ""))
    OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    DEEPSEEK_API_BASE = os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1")
    DEEPSEEK_API_KEY = _clean_key(os.getenv("DEEPSEEK_API_KEY", ""))
    DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")

    INIT_ADMIN_USERNAME = os.getenv("INIT_ADMIN_USERNAME", "admin")
    INIT_ADMIN_PASSWORD = os.getenv("INIT_ADMIN_PASSWORD", "admin123")
    INIT_ADMIN_NAME = os.getenv("INIT_ADMIN_NAME", "System Admin")
    INIT_USER_PASSWORD = os.getenv("INIT_USER_PASSWORD", "123")

    # Local Whisper (optional): tiny/base/small when OPENAI_API_KEY is unset
    WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")

    # 百度云通用物体识别（图像场景 → 多场景 slug），用于 /vision/analyze
    BAIDU_API_KEY = _clean_key(os.getenv("BAIDU_API_KEY", ""))
    BAIDU_SECRET_KEY = _clean_key(os.getenv("BAIDU_SECRET_KEY", ""))
    BAIDU_SCENE_ENABLED = os.getenv("BAIDU_SCENE_ENABLED", "1").strip().lower() not in (
        "0",
        "false",
        "no",
        "off",
    )
