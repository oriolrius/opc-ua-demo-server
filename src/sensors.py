"""
Layer 3: Sensor model.

Transforms ideal process values into realistic measurements by applying:
- Additive Gaussian measurement noise
- Low-pass anti-alias filter (scipy.signal Butterworth, stepped sample-by-sample)
- Quantization (ADC resolution)
- Deadband (suppress changes smaller than threshold)
- Clamp (physical sensor range limits)
"""
import random

import numpy as np
from scipy.signal import butter, sosfilt, sosfilt_zi


class SensorModel:
    def __init__(self, config: dict | None, publish_dt: float = 1.0):
        if config is None:
            config = {}
        self.noise_std = config.get("noise_std", 0)
        self.quantization = config.get("quantization", 0)
        self.deadband = config.get("deadband", 0)
        self.clamp = config.get("clamp")
        self._last_output: float | None = None

        # Optional Butterworth low-pass filter (scipy.signal)
        lpf_cutoff = config.get("lpf_cutoff")
        self._sos = None
        if lpf_cutoff and publish_dt > 0:
            fs = 1.0 / publish_dt
            nyquist = fs / 2
            if lpf_cutoff < nyquist:
                order = config.get("lpf_order", 2)
                self._sos = butter(order, lpf_cutoff, btype="low", fs=fs, output="sos")
                self._zi = sosfilt_zi(self._sos) * 0

    def apply(self, value: float) -> float:
        # Measurement noise
        if self.noise_std > 0:
            value += random.gauss(0, self.noise_std)

        # Low-pass filter (sample-by-sample IIR)
        if self._sos is not None:
            filtered, self._zi = sosfilt(self._sos, np.array([value]), zi=self._zi)
            value = float(filtered[0])

        # Quantization
        if self.quantization > 0:
            value = round(value / self.quantization) * self.quantization

        # Deadband
        if self.deadband > 0 and self._last_output is not None:
            if abs(value - self._last_output) < self.deadband:
                return self._last_output

        # Clamp
        if self.clamp:
            value = max(self.clamp[0], min(self.clamp[1], value))

        self._last_output = value
        return value
