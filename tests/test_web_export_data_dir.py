"""export_web refuses to export into the brain data folder itself.

`flybrain build` writes a brain.json (neuron groups) into the data folder
and export_web writes its own brain.json (weights parts) into the export
folder, so exporting into the data folder silently replaced the build's
copy.
"""
import json

import numpy as np
import pytest
from scipy import sparse

from flybrain.web import export_web


def test_export_web_refuses_the_data_folder(tmp_path):
    n = 3
    sparse.save_npz(tmp_path / "weights.npz",
                    sparse.csr_matrix((n, n), dtype=np.float32), compressed=False)
    np.savez(tmp_path / "brain.npz",
             superclass=np.array(["cb_intrinsic"] * n),
             cell_type=np.array(["N"] * n),
             side=np.array([""] * n))
    build_info = {"neurons": n, "groups": {"escape_L": 1}}
    (tmp_path / "brain.json").write_text(json.dumps(build_info))

    with pytest.raises(ValueError, match="brain data folder"):
        export_web(tmp_path, data=tmp_path)

    assert json.loads((tmp_path / "brain.json").read_text()) == build_info
    assert not (tmp_path / "meta.bin").exists()
