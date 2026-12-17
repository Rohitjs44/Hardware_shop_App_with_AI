from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./dev.db"
    jwt_secret: str = "dev-secret-change-me"
    jwt_expire_minutes: int = 60 * 24
    debug: bool = True            # debug=True: OTP response mein dikhega (SMS abhi nahi)
    owner_phones: str = ""
    developer_phones: str = ""
    allowed_origins: str = "*"          # online: "same-origin" (app aur API ek hi jagah se chalte hain)
    enable_docs: bool = True            # online: false (/docs band)
    auth_mode: str = "both"             # "both" (PIN + OTP), "pin" ya "otp"
    sms_webhook_url: str = ""           # asli SMS ke liye (khali ho to OTP sirf DEBUG demo mein screen pe dikhta hai)
    sms_webhook_token: str = ""         # webhook ka bearer token (optional)
    fast2sms_api_key: str = ""          # Fast2SMS (Quick SMS route, DLT ke bina). Key Dev API page par milti hai
    utc_offset_minutes: int = 330       # dashboard ke "aaj" ke liye local time (India = +5:30 = 330)
    sms_daily_limit: int = 100          # 24 ghante mein max kitne OTP SMS (kharcha control)
    allow_staff_otp_demo: bool = False  # sirf tests ke liye: demo OTP se owner/developer login
    staff_setup_code: str = ""          # owner/developer ka PIN set karne ka secret code
    ai_provider: str = "gemini"         # "gemini" (free tier) ya "claude"
    gemini_api_key: str = ""            # aistudio.google.com se free key
    gemini_thinking: str = "low"        # minimal / low / medium / high. Kam = tez jawab. Khali = model ka default
    gemini_model: str = "gemini-3.5-flash"   # chalta na ho to AI Studio mein naam dekh ke badlo
    anthropic_api_key: str = ""         # sirf tab jab ai_provider=claude
    ai_model: str = "claude-haiku-5-5"  # sirf claude ke liye
    ai_daily_limit: int = 50            # ek user ke din ke max AI messages


settings = Settings()