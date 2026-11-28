from pydantic_settings import BaseSettings


class APIConfig(BaseSettings):
    host: str = "0.0.0.0"
    port: int = 8100
    debug: bool = False
    secure_cookies: bool = False
    forwarded_allow_ips: str = '127.0.0.1'

    class Config:
        env_prefix = 'API_'
