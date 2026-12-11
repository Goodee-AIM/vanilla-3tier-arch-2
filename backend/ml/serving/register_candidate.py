import argparse
import os
import sys
from pathlib import Path

import mlflow
import pandas as pd
from mlflow import MlflowClient
from mlflow.models import infer_signature


BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

from mlflow_model import CncWearPointModel


DEFAULT_MODEL_NAME = "cnc-wearpoint-multitask"
DEFAULT_EXPERIMENT_NAME = "CNC-wear-predict-type-classification"


def main():
    parser = argparse.ArgumentParser()

    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--checkpoint", type=Path, help="Path to a PyTorch checkpoint")
    source.add_argument("--onnx-dir", type=Path, help="Directory containing ONNX artifacts")

    parser.add_argument("--tracking-uri", default=os.getenv("MLFLOW_TRACKING_URI"))
    parser.add_argument("--experiment", default=DEFAULT_EXPERIMENT_NAME)
    parser.add_argument("--model-name", default=DEFAULT_MODEL_NAME)
    parser.add_argument("--alias", help="Optionally point this alias at the new version.")
    parser.add_argument(
        "--force-alias",
        action="store_true",
        help="Allow moving an alias that already points to another version.",
    )
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument(
        "--requirements",
        type=Path,
        help="Requirements file to package. Required for PyTorch checkpoint registration.",
    )

    args = parser.parse_args()

    if not args.tracking_uri:
        parser.error("set --tracking-uri or MLFLOW_TRACKING_URI explicitly")
    if args.batch_size < 1:
        parser.error("--batch-size must be positive")

    if args.onnx_dir is not None:
        onnx_dir = args.onnx_dir.resolve()
        artifact_paths = {
            "image_encoder": onnx_dir / "image_encoder.onnx",
            "sensor_fusion_heads": onnx_dir / "sensor_fusion_heads.onnx",
            "preprocessing_metadata": onnx_dir / "metadata.json",
        }
        runtime = "onnxruntime"
        inference_file = "onnx_inference.py"
    else:
        if args.requirements is None:
            parser.error("--checkpoint requires --requirements with PyTorch dependencies")

        artifact_paths = {"checkpoint": args.checkpoint.resolve()}
        runtime = "pytorch"
        inference_file = "inference.py"

    for path in artifact_paths.values():
        if not path.is_file():
            raise FileNotFoundError(f"Model artifact not found: {path}")

    artifacts = {name: str(path) for name, path in artifact_paths.items()}

    requirements_path = (args.requirements or BASE_DIR / "requirements.txt").resolve()
    if not requirements_path.is_file():
        raise FileNotFoundError(f"Requirements file not found: {requirements_path}")

    code_paths = [
        str(BASE_DIR / "mlflow_model.py"),
        str(BASE_DIR / inference_file),
        str(BASE_DIR / "preprocessing.py"),
    ]

    # Examples define the signature without running inference on placeholder files.
    input_example = pd.DataFrame(
        [
            {
                "image_path": "image.png",
                "sensor_path": "sensor.csv",
                "crop_left": 0,
                "crop_top": 0,
                "crop_right": 600,
                "crop_bottom": 400,
            }
        ]
    )
    output_example = pd.DataFrame(
        [
            {
                "epoch": 10,
                "predicted_wear_um": 65.25,
                "flank_wear_probability": 1.0,
                "predicted_type": "flank_wear",
                "threshold": 0.5,
                "window_count": 127,
                "sampling_hz": 1623.98,
                "cut_start_index": 15894,
                "cut_end_index_exclusive": 81382,
            }
        ]
    )
    signature = infer_signature(input_example, output_example)

    mlflow.set_tracking_uri(args.tracking_uri)
    mlflow.set_experiment(args.experiment)

    with mlflow.start_run(run_name=f"register-epoch10-{runtime}-candidate") as run:
        mlflow.set_tags(
            {
                "model_role": "multitask",
                "checkpoint_epoch": "10",
                "deployment_status": "candidate",
                "inference_batch_size": str(args.batch_size),
                "runtime": runtime,
                "dependency_pins": "pending",
            }
        )

        model_info = mlflow.pyfunc.log_model(
            name="model",
            python_model=CncWearPointModel(
                batch_size=args.batch_size,
                device="cpu",
            ),
            artifacts=artifacts,
            code_paths=code_paths,
            registered_model_name=args.model_name,
            signature=signature,
            pip_requirements=str(requirements_path),
            metadata={
                "runtime": runtime,
                "batch_size": args.batch_size,
                "device": "cpu",
            },
        )

        version = model_info.registered_model_version
        if version is None:
            raise RuntimeError(
                "Model was logged but no registered model version was returned."
            )

        if args.alias:
            client = MlflowClient()
            existing = next(
                (
                    str(model_version.version)
                    for model_version in client.get_registered_model(
                        args.model_name
                    ).latest_versions
                    if args.alias in (model_version.aliases or [])
                ),
                None,
            )
            # Read the alias mapping from the registered model, including older versions.
            aliases = client.get_registered_model(args.model_name).aliases or {}
            existing = str(aliases[args.alias]) if args.alias in aliases else None

            if existing not in (None, str(version)) and not args.force_alias:
                print(
                    f"alias '{args.alias}' already points to v{existing}. "
                    "Use --force-alias or model_lifecycle.py promote to move it."
                )
            else:
                client.set_registered_model_alias(args.model_name, args.alias, str(version))
                print(f"alias={args.alias} -> v{version}")

        print("MLflow registration complete")
        print(f"run_id={run.info.run_id}")
        print(f"model_name={args.model_name}")
        print(f"version={version}")
        print(f"model_uri=models:/{args.model_name}/{version}")


if __name__ == "__main__":
    main()
