import os


class Settings:
    APP_NAME = "iot-recovery-controller"

    # NHN Cloud KR1
    NHN_AUTH_URL = (
        "https://oauth.api.nhncloudservice.com"
    )
    NHN_COMPUTE_ENDPOINT = (
        "https://kr1-api-instance-infrastructure.nhncloudservice.com"
    )

    # User Access Key
    NHN_ACCESS_KEY_ID = os.getenv("NHN_ACCESS_KEY_ID", "")
    NHN_SECRET_ACCESS_KEY = os.getenv("NHN_SECRET_ACCESS_KEY", "")

    # Instance service Appkey
    NHN_INSTANCE_APPKEY = os.getenv("NHN_INSTANCE_APPKEY", "")

    # Recovery target
    NHN_INSTANCE_ID = os.getenv(
        "NHN_INSTANCE_ID",
        "c2ab6c53-817d-4536-af67-6057d1ef0d86"
    )

    # Recovery policy
    RECOVERY_COOLDOWN_SECONDS = int(
        os.getenv("RECOVERY_COOLDOWN_SECONDS", "300")
    )


settings = Settings()
