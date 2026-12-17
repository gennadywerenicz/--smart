"""Тесты каркаса Edge AI на фейковых моделях. Запуск: python3 -m unittest."""
from __future__ import annotations

import time
import unittest

from audio_tflite import AudioTfliteAdapter
from control import Danger, DecisionLayer
from edge_ai_base import Detection, ModelAdapter, Observation, Status
from vision_adapter import VisionAdapter


class FakeModel(ModelAdapter):
    def __init__(self, obs: Observation) -> None:
        super().__init__(obs.source, obs.model)
        self._obs = obs

    def load(self) -> None:
        self.is_loaded = True

    def predict(self, data, captured_at_ns: int) -> Observation:
        return self._obs


class BrokenModel(ModelAdapter):
    def load(self) -> None:
        self.is_loaded = True

    def predict(self, data, captured_at_ns: int) -> Observation:
        raise RuntimeError("weights corrupted")


def obs(status=Status.OK, detections=(), captured=None, source="ultrasound"):
    return Observation(
        source=source, model="fake@dev",
        captured_at_ns=time.monotonic_ns() if captured is None else captured,
        status=status, detections=detections,
    )


class TestContract(unittest.TestCase):
    def test_model_error_is_not_clear(self) -> None:
        model = BrokenModel("camera_front", "broken@dev")
        model.load()
        result = model.predict_timed(object(), time.monotonic_ns())
        self.assertIs(result.status, Status.MODEL_ERROR)
        decision = DecisionLayer().decide(
            [result], now_ns=time.monotonic_ns()
        )
        self.assertIs(decision.danger, Danger.DEGRADED)

    def test_none_input_is_no_data(self) -> None:
        model = FakeModel(obs())
        model.load()
        result = model.predict_timed(None, time.monotonic_ns())
        self.assertIs(result.status, Status.NO_DATA)

    def test_stale_observation_is_degraded(self) -> None:
        old = obs(captured=time.monotonic_ns() - 10_000_000_000)
        decision = DecisionLayer(max_age_ms=300).decide(
            [old], now_ns=time.monotonic_ns()
        )
        self.assertIs(decision.danger, Danger.DEGRADED)

    def test_empty_ok_is_clear(self) -> None:
        decision = DecisionLayer().decide(
            [obs()], now_ns=time.monotonic_ns()
        )
        self.assertIs(decision.danger, Danger.CLEAR)


class TestDecision(unittest.TestCase):
    def test_danger_by_range_not_score(self) -> None:
        # Уверенный, но далёкий объект безопаснее неуверенного близкого.
        far_sure = obs(detections=(Detection("manhole", 0.99, range_m=10.0),))
        near_unsure = obs(detections=(Detection("obstacle", 0.4, range_m=0.3),))
        layer = DecisionLayer()
        self.assertIs(
            layer.decide([far_sure], now_ns=time.monotonic_ns()).danger,
            Danger.CLEAR,
        )
        self.assertIs(
            DecisionLayer().decide(
                [near_unsure], now_ns=time.monotonic_ns()
            ).danger,
            Danger.STOP,
        )

    def test_ttc_stop(self) -> None:
        moving = obs(detections=(Detection("vehicle", 0.8, range_m=10.0),))
        decision = DecisionLayer().decide(
            [moving], now_ns=time.monotonic_ns(),
            closing_speed_mps={"ultrasound": 20.0},
        )
        self.assertIs(decision.danger, Danger.STOP)

    def test_stop_hysteresis(self) -> None:
        layer = DecisionLayer(release_frames=2)
        near = obs(detections=(Detection("obstacle", 1.0, range_m=0.3),))
        self.assertIs(
            layer.decide([near], now_ns=time.monotonic_ns()).danger,
            Danger.STOP,
        )
        # Один чистый кадр STOP не отпускает, второй отпускает.
        self.assertIs(
            layer.decide([obs()], now_ns=time.monotonic_ns()).danger,
            Danger.STOP,
        )
        self.assertIs(
            layer.decide([obs()], now_ns=time.monotonic_ns()).danger,
            Danger.CLEAR,
        )


class TestVision(unittest.TestCase):
    def test_all_objects_and_sector(self) -> None:
        adapter = VisionAdapter(
            lambda frame: [
                {"label": "manhole", "score": 0.9,
                 "bbox_xyxy": [0, 10, 100, 110]},      # слева
                {"label": "rebar", "score": 0.7,
                 "bbox_xyxy": [540, 10, 640, 110]},    # справа
            ],
            image_width_px=640, horizontal_fov_deg=60,
        )
        adapter.load()
        result = adapter.predict_timed(object(), time.monotonic_ns())
        self.assertEqual(len(result.detections), 2)
        self.assertLess(result.detections[0].sector_deg, 0)
        self.assertGreater(result.detections[1].sector_deg, 0)


class FakeInterpreter:
    """Минимум TFLite API: set_tensor -> invoke -> get_tensor."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self._tensor = None

    def allocate_tensors(self) -> None:
        self.calls.append("allocate")

    def get_input_details(self):
        return [{"index": 0, "dtype": float, "quantization": (0.0, 0)}]

    def get_output_details(self):
        return [{"index": 1, "dtype": float, "quantization": (0.0, 0)}]

    def set_tensor(self, index, value) -> None:
        self.calls.append("set")
        self._tensor = value

    def invoke(self) -> None:
        self.calls.append("invoke")

    def get_tensor(self, index):
        self.calls.append("get")
        return FakeArray([0.1, 0.8, 0.1])


class FakeArray:
    """Замена numpy-массива для теста без зависимости от numpy."""

    def __init__(self, values) -> None:
        self._values = values

    def astype(self, dtype):
        return self

    def reshape(self, shape):
        return self._values


class TestAudio(unittest.TestCase):
    def test_tflite_call_order_and_labels(self) -> None:
        interp = FakeInterpreter()
        adapter = AudioTfliteAdapter(
            interp, ["silence", "vehicle", "shout"],
            preprocess=lambda raw: FakeArray([0.0]),
            min_score=0.5,
        )
        adapter.load()
        result = adapter.predict_timed(object(), time.monotonic_ns())
        self.assertEqual(interp.calls, ["allocate", "set", "invoke", "get"])
        self.assertEqual(
            [d.label for d in result.detections], ["vehicle"]
        )
        # Один микрофон направление не даёт.
        self.assertIsNone(result.detections[0].sector_deg)


if __name__ == "__main__":
    unittest.main()
