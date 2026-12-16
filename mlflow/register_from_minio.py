import os
import subprocess
import sys
import tempfile
from pathlib import Path

import boto3


def required_env(name):
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Required environment variable is missing: {name}")
    return value


def main():
    endpoint = required_env("MLFLOW_S3_ENDPOINT_URL")
    tracking_uri = required_env("MLFLOW_TRACKING_URI")

    bucket = os.getenv("MODEL_BUCKET", "aim-models")
    prefix = os.getenv("MODEL_PREFIX", "onnx/")
    model_name = os.getenv(
        "MODEL_NAME",
        "cnc-wearpoint-multitask-onnx-test",
    )
    batch_size = os.getenv("INFERENCE_BATCH_SIZE", "32")

    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=required_env("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=required_env("AWS_SECRET_ACCESS_KEY"),
        region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
    )

    files = [
        "image_encoder.onnx",
        "sensor_fusion_heads.onnx",
        "metadata.json",
    ]

    with tempfile.TemporaryDirectory(prefix="model-register-") as temp:
        onnx_dir = Path(temp) / "onnx"
        onnx_dir.mkdir()

        for filename in files:
            key = f"{prefix.rstrip('/')}/{filename}"
            destination = onnx_dir / filename

            print(f"Downloading s3://{bucket}/{key}", flush=True)
            s3.download_file(bucket, key, str(destination))
            print(
                f"Downloaded {filename}: {destination.stat().st_size} bytes",
                flush=True,
            )

        command = [
            sys.executable,
            "/opt/register/serving/register_candidate.py",
            "--onnx-dir",
            str(onnx_dir),
            "--tracking-uri",
            tracking_uri,
            "--model-name",
            model_name,
            "--batch-size",
            batch_size,
        ]

        print(f"Registering model: {model_name}", flush=True)
        subprocess.run(command, check=True)


if __name__ == "__main__":
    main()
