import json
from pathlib import Path

import numpy as np
import onnxruntime as ort

from preprocessing import preprocess_image, preprocess_sensor


def load_model(image_encoder_path, fusion_path, metadata_path):
    providers = ["CPUExecutionProvider"]
    image_encoder = ort.InferenceSession(
        str(image_encoder_path), providers=providers
    )
    fusion = ort.InferenceSession(str(fusion_path), providers=providers)

    with Path(metadata_path).open(encoding="utf-8") as file:
        metadata = json.load(file)

    return (image_encoder, fusion), metadata


def predict_record(model, checkpoint, image_path, sensor_path, crop, batch_size=32):
    if batch_size < 1:
        raise ValueError("batch_size must be positive.")

    image_encoder, fusion = model
    image = np.asarray(
        preprocess_image(image_path, crop, checkpoint), dtype=np.float32
    )[None, ...]
    windows, (start, end), fs_hz = preprocess_sensor(sensor_path, checkpoint)
    windows = np.asarray(windows, dtype=np.float32)
    window_count = len(windows)

    if window_count == 0:
        raise ValueError("No sensor windows available for inference.")

    image_feature = image_encoder.run(
        ["image_feature"], {"image": image}
    )[0]
    wear_sum = 0.0
    probability_sum = 0.0

    for offset in range(0, window_count, batch_size):
        wear, logits = fusion.run(
            ["wear", "logits"],
            {
                "image_feature": image_feature,
                "sensor": windows[offset : offset + batch_size],
            },
        )
        # Numerically stable sigmoid, applied before the window average.
        probabilities = np.exp(-np.logaddexp(0.0, -logits))
        wear_sum += float(wear.sum(dtype=np.float64))
        probability_sum += float(probabilities.sum(dtype=np.float64))

    probability = probability_sum / window_count
    threshold = float(checkpoint["cls_threshold"])

    return {
        "epoch": int(checkpoint["epoch"]),
        "predicted_wear_um": wear_sum / window_count,
        "flank_wear_probability": probability,
        "predicted_type": (
            "flank_wear" if probability >= threshold else "other_wear"
        ),
        "threshold": threshold,
        "window_count": window_count,
        "sampling_hz": fs_hz,
        "cut_start_index": start,
        "cut_end_index_exclusive": end,
    }
