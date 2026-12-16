import sys
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
import common


def test_to_vec_formats_values():
    assert common.to_vec([1, 2.5, -3]) == "[1.0,2.5,-3.0]"


def test_embed_rejects_dimension_mismatch():
    response = Mock()
    response.json.return_value = {"embeddings": [[1.0]]}
    with patch("common.httpx.post", return_value=response), pytest.raises(RuntimeError, match="dimension mismatch"):
        common.embed(["test"])


def test_embed_raises_http_errors():
    response = Mock()
    response.raise_for_status.side_effect = RuntimeError("offline")
    with patch("common.httpx.post", return_value=response), pytest.raises(RuntimeError, match="offline"):
        common.embed(["test"])
