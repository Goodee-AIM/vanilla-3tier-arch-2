import argparse
import json
from pathlib import Path

import torch
from torch import nn

from inference import load_model


METADATA_KEYS = (
    "epoch",
    "cls_threshold",
    "image_size",
    "sensor_channel",
    "use_hampel",
    "rms_window_ms",
    "window_size",
    "fy_mean",
    "fy_std",
)


class SensorFusionHeads(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, image_feature, sensor):
        sensor_feature = self.model.fy_encoder(sensor).flatten(1)
        image_features = image_feature.expand(sensor.shape[0], -1)
        features = torch.cat((image_features, sensor_feature), dim=1)
        embedding = self.model.fusion_embedding(features)
        return self.model.regressor(embedding), self.model.classifier(embedding)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    model, checkpoint = load_model(args.checkpoint, torch.device("cpu"))

    metadata = {key: checkpoint[key] for key in METADATA_KEYS}
    if metadata["use_hampel"]:
        metadata["hampel_window_size"] = checkpoint["hampel_window_size"]
        metadata["hampel_n_sigmas"] = checkpoint["hampel_n_sigmas"]

    height, width = map(int, metadata["image_size"])
    image = torch.zeros(1, 3, height, width, dtype=torch.float32)
    sensor = torch.zeros(2, 1, int(metadata["window_size"]), dtype=torch.float32)
    fusion = SensorFusionHeads(model).eval()

    args.output_dir.mkdir(parents=True, exist_ok=True)

    with torch.no_grad():
        image_feature = model.image_encoder(image)

        torch.onnx.export(
            model.image_encoder,
            (image,),
            str(args.output_dir / "image_encoder.onnx"),
            input_names=["image"],
            output_names=["image_feature"],
            opset_version=17,
            dynamo=False,
        )

        torch.onnx.export(
            fusion,
            (image_feature, sensor),
            str(args.output_dir / "sensor_fusion_heads.onnx"),
            input_names=["image_feature", "sensor"],
            output_names=["wear", "logits"],
            dynamic_axes={
                "sensor": {0: "batch"},
                "wear": {0: "batch"},
                "logits": {0: "batch"},
            },
            opset_version=17,
            dynamo=False,
        )

    (args.output_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(f"Exported ONNX artifacts to {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
