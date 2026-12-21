"""Single-worker feature extractor contract; no automatic identity linking."""
from abc import ABC, abstractmethod
import numpy as np
from .models import AppearanceEmbedding, ModelIdentity, ReIDInput


class ReIDError(RuntimeError):
    pass


class ReIDExtractor(ABC):
    def __init__(self, model: ModelIdentity):
        if not isinstance(model, ModelIdentity):
            raise ValueError('Expected model identity')
        self._model = model
        self._closed = False

    @property
    def model(self):
        return self._model

    @property
    def is_closed(self):
        return self._closed

    def extract(self, item: ReIDInput) -> AppearanceEmbedding:
        if self._closed:
            raise ReIDError('Extractor closed')
        if not isinstance(item, ReIDInput):
            raise ValueError('Expected ReIDInput')
        crop = item.crop()
        try:
            return AppearanceEmbedding(item.observation, self.model, self._extract(crop))
        except Exception as exc:
            raise ReIDError('Feature extraction failed') from exc

    @abstractmethod
    def _extract(self, crop: np.ndarray):
        """Return one raw feature vector from a copied uint8 BGR crop."""
        raise NotImplementedError

    def _close(self):
        pass

    def close(self):
        if not self._closed:
            self._closed = True
            self._close()

    def __enter__(self):
        if self._closed:
            raise ReIDError('Extractor closed')
        return self

    def __exit__(self, *args):
        self.close()
