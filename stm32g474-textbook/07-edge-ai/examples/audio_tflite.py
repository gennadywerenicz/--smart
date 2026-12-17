"""Audio-адаптер TFLite: правильный вызов interpreter.

У Interpreter нет predict(): нужны set_tensor -> invoke -> get_tensor,
предобработка входа под форму/тип модели и разбор выхода с учётом
квантования. Один микрофон направление не даёт, поэтому sector_deg
остаётся None, а не выдуманной константой.
"""
from __future__ import annotations

from typing import Any, Callable, Sequence

from edge_ai_base import Detection, ModelAdapter, Observation, Status

# Предобработка: сырой звук -> массив точно формы входа модели.
Preprocess = Callable[[Any], Any]


class AudioTfliteAdapter(ModelAdapter):
    def __init__(
        self,
        interpreter: Any,
        labels: Sequence[str],
        preprocess: Preprocess,
        *,
        source: str = "mic",
        model: str = "audio-tflite@dev",
        min_score: float = 0.0,
    ) -> None:
        super().__init__(source, model)
        self._interp = interpreter
        self._labels = list(labels)
        self._preprocess = preprocess
        self._min_score = min_score
        self._input = None
        self._output = None

    def load(self) -> None:
        self._interp.allocate_tensors()
        inputs = self._interp.get_input_details()
        outputs = self._interp.get_output_details()
        if len(inputs) != 1 or len(outputs) != 1:
            raise ValueError(
                "каркас рассчитан на один вход и один выход; "
                "многоголовую модель разбирать отдельным адаптером"
            )
        self._input, self._output = inputs[0], outputs[0]
        self.is_loaded = True

    @staticmethod
    def _quantize(values: Any, detail: dict) -> Any:
        """float -> квантованный вход, если модель int8/uint8."""
        scale, zero_point = detail.get("quantization", (0.0, 0))
        dtype = detail["dtype"]
        if not scale:  # float-модель: только привести тип
            return values.astype(dtype)
        import numpy as np

        q = np.round(values / scale + zero_point)
        info = np.iinfo(dtype)
        return np.clip(q, info.min, info.max).astype(dtype)

    @staticmethod
    def _dequantize(values: Any, detail: dict) -> list[float]:
        scale, zero_point = detail.get("quantization", (0.0, 0))
        flat = values.reshape(-1)
        if not scale:
            return [float(v) for v in flat]
        return [float((int(v) - zero_point) * scale) for v in flat]

    def predict(self, data: Any, captured_at_ns: int) -> Observation:
        if not self.is_loaded:
            raise RuntimeError("load() не вызван")
        features = self._preprocess(data)
        self._interp.set_tensor(
            self._input["index"], self._quantize(features, self._input)
        )
        self._interp.invoke()
        raw = self._interp.get_tensor(self._output["index"])
        scores = self._dequantize(raw, self._output)
        if len(scores) != len(self._labels):
            raise ValueError(
                f"выход модели {len(scores)} чисел, меток {len(self._labels)}"
            )
        detections = tuple(
            Detection(label=label, score=score)
            for label, score in zip(self._labels, scores)
            if score >= self._min_score
        )
        return Observation(
            source=self.source, model=self.model,
            captured_at_ns=captured_at_ns, status=Status.OK,
            detections=detections,
        )


def load_interpreter(model_path: str) -> Any:
    """Создать interpreter из доступного runtime, честно сообщив об отсутствии."""
    try:
        from tflite_runtime.interpreter import Interpreter  # type: ignore
    except ImportError:
        try:
            from ai_edge_litert.interpreter import Interpreter  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "нет tflite_runtime и ai_edge_litert; "
                "установите runtime под целевое железо"
            ) from exc
    return Interpreter(model_path=model_path)
