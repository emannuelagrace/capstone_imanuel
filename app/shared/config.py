from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import field_validator


class Settings(BaseSettings):
    PROJECT_NAME: str = "RCIP Platform"
    ENVIRONMENT: str = "development"

    # Kredensial WAJIB dari environment variable / file .env — tidak ada nilai cadangan di kode.
    DATABASE_URL: str = ""
    REDIS_URL: str = "redis://localhost:6379/0"

    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ACCESS_KEY: str = ""
    MINIO_SECRET_KEY: str = ""  
    MINIO_BUCKET_NAME: str = "rcip-corpus"
 

    JWT_SECRET_KEY: str = ""    
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30      # TRD §11.3: token akses 30 menit
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7         # refresh token berotasi 7 hari

    # Event outbox langsung disampaikan setelah permintaan; worker Celery tetap menjadi cadangan
    EVENTS_INLINE: bool = True

    # Pemindai malware (kosong = hanya pemeriksaan statis)
    CLAMAV_HOST: str = ""
    CLAMAV_PORT: int = 3310
    CLAMAV_REQUIRED: bool = False

    # Alamat web yang boleh memanggil API, pisahkan dengan koma
    CORS_ORIGINS: str = "http://localhost:5173"
    # Kontak pada User-Agent saat mengambil URL terkurasi
    FETCH_CONTACT: str = "rcip-capstone@ukdw.ac.id"

    OPENAI_API_KEY: str = ""
    LLM_MODEL_NAME: str = "gpt-4o-mini"
    GOOGLE_API_KEY: str = ""
    LLM_BASE_URL: str = "https://api.openai.com/v1"

    # Sinkronisasi korpus tim lewat Git (app/corpus/sync.py): ekspor otomatis saat korpus berubah
    # & impor otomatis saat api menyala. Set false di .env untuk mematikan.
    CORPUS_SYNC_AUTO: bool = True
    # Asisten AI (app/agent): hanya menyusun draf & saran. Nonaktif kecuali dinyalakan dengan sengaja.
    AGENT_ENABLED: bool = False
    AGENT_ALLOW_INTERNAL_DATA: bool = False   # True = profil/bukti/temuan BOLEH dikirim ke LLM (hanya data sintetis!)
    AGENT_SEND_EVIDENCE_TEXT: bool = False    # True = isi berkas bukti ikut dikirim
    AGENT_MAX_ITEMS: int = 10                 # batas item per tahap per putaran (kontrol biaya)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def check_required(self) -> None:
        """Hentikan aplikasi dengan pesan jelas bila kredensial wajib belum diisi di .env."""
        missing = [k for k in ("DATABASE_URL", "JWT_SECRET_KEY") if not getattr(self, k).strip()]
        if missing:
            raise RuntimeError(
                f"Environment variable wajib belum diisi: {', '.join(missing)}. "
                "Salin .env.example menjadi .env lalu lengkapi nilainya (lihat README bagian Keamanan).")

    def assert_safe_for_environment(self) -> None:
        """Tolak start di produksi dengan secret bawaan; peringatan di pengembangan."""
        import logging
        weak = len(self.JWT_SECRET_KEY) < 32 or self.JWT_SECRET_KEY.startswith(("change_this", "dev_only", "ganti"))
        if weak and self.ENVIRONMENT.lower() == "production":
            raise RuntimeError("JWT_SECRET_KEY bawaan/lemah tidak boleh dipakai di production")
        if weak:
            logging.getLogger("rcip.config").warning("JWT_SECRET_KEY bawaan dipakai — hanya untuk pengembangan")
    @field_validator("OPENAI_API_KEY", "GOOGLE_API_KEY", mode="before")
    @classmethod
    def _placeholder_is_empty(cls, v):
        v = (v or "").strip()
        return "" if v.lower().startswith(("isi_", "ganti", "your_", "changeme", "xxx")) else v
            
    


settings = Settings()
settings.check_required()
# Hosting (mis. Render) memberi alamat "postgres://" / "postgresql://"; aplikasi memakai driver psycopg 3
if settings.DATABASE_URL.startswith(("postgres://", "postgresql://")):
    settings.DATABASE_URL = "postgresql+psycopg://" + settings.DATABASE_URL.split("://", 1)[1]
    