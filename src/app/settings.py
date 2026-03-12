import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    db_dsn: str                = os.getenv("DB_DSN", "postgresql+psycopg://postgres:postgres@localhost:5432/dotfi")

    telegram_bot_token: str    = os.getenv("TELEGRAM_BOT_TOKEN", "")
    telegram_admin_chat_id: str = os.getenv("TELEGRAM_ADMIN_CHAT_ID", "")

    cloudflare_api_token: str  = os.getenv("CLOUDFLARE_API_TOKEN", "")
    cloudflare_account_id: str = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")

    vps_origin_ip: str         = os.getenv("VPS_ORIGIN_IP", "")

    # Traficom EPP (mTLS + EPP login)
    traficom_epp_host: str     = os.getenv("TRAFICOM_EPP_HOST", "epp.domain.fi")
    traficom_epp_port: int     = int(os.getenv("TRAFICOM_EPP_PORT", "700"))
    traficom_epp_user: str     = os.getenv("TRAFICOM_EPP_USER", "")
    traficom_epp_pass: str     = os.getenv("TRAFICOM_EPP_PASS", "")
    traficom_cert_path: str    = os.getenv("TRAFICOM_CERT_PATH", "")
    traficom_key_path: str     = os.getenv("TRAFICOM_KEY_PATH", "")
    traficom_registrar_handle: str = os.getenv("TRAFICOM_REGISTRAR_HANDLE", "")
    traficom_registrant_contact_id: str = os.getenv("TRAFICOM_REGISTRANT_CONTACT_ID", "")

    # Drop list — Traficom OData API (public, no auth required)
    odata_window_days: int     = int(os.getenv("ODATA_WINDOW_DAYS", "30"))
    droplist_top_n: int        = int(os.getenv("DROPLIST_TOP_N", "40"))

    # Sedo marketplace API
    sedo_username: str         = os.getenv("SEDO_USERNAME", "")
    sedo_password: str         = os.getenv("SEDO_PASSWORD", "")
    sedo_partner_id: str       = os.getenv("SEDO_PARTNER_ID", "")
    sedo_sign_key: str         = os.getenv("SEDO_SIGN_KEY", "")
    sedo_default_price_eur: float     = float(os.getenv("SEDO_DEFAULT_PRICE_EUR", "490"))
    sedo_default_min_price_eur: float = float(os.getenv("SEDO_DEFAULT_MIN_PRICE_EUR", "99"))

    # GoDaddy / Afternic marketplace API
    godaddy_api_key: str       = os.getenv("GODADDY_API_KEY", "")
    godaddy_api_secret: str    = os.getenv("GODADDY_API_SECRET", "")
    godaddy_api_env: str       = os.getenv("GODADDY_API_ENV", "production")

    # Dan.com marketplace API
    dan_api_token: str         = os.getenv("DAN_API_TOKEN", "")

    mail_from: str             = os.getenv("MAIL_FROM", "")
    mail_to: str               = os.getenv("MAIL_TO", "")
    smtp_host: str             = os.getenv("SMTP_HOST", "")
    smtp_port: int             = int(os.getenv("SMTP_PORT", "587"))
    smtp_user: str             = os.getenv("SMTP_USER", "")
    smtp_pass: str             = os.getenv("SMTP_PASS", "")

    anthropic_api_key: str     = os.getenv("ANTHROPIC_API_KEY", "")
    llm_top_n: int             = int(os.getenv("LLM_TOP_N", "40"))

    # Internal hostname used for the API/admin interface (not a lander domain)
    api_hostname: str          = os.getenv("API_HOSTNAME", "localhost")

    # Shared secret for the catch intake API (POST /api/caught)
    # Leave empty to allow unauthenticated access (safe when bound to localhost only)
    catch_api_key: str         = os.getenv("CATCH_API_KEY", "")


settings = Settings()
