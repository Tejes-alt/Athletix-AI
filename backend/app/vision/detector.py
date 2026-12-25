import atexit, hashlib, os, threading
# Matched across two independent npm copies; not confirmed against a Google-published hash.
SHA256="5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1"
def model_path(): return os.getenv("POSE_MODEL_PATH","models/pose_landmarker_full.task")
def valid(p):
    """A custom POSE_MODEL_PATH model can set POSE_MODEL_SHA256."""
    if not os.path.isfile(p): return False
    with open(p,"rb") as fh: return hashlib.file_digest(fh,"sha256").hexdigest()==os.getenv("POSE_MODEL_SHA256",SHA256)
_lock=threading.Lock(); _model=None
class DetectorUnavailable(RuntimeError): pass
def detect(rgb):
    """Return the landmark list of each detected person."""
    global _model
    path=model_path()
    if _model is None and not valid(path):
        raise DetectorUnavailable("Pose model is missing or fails its checksum. Run: python -m scripts.setup_model")
    import mediapipe as mp
    with _lock:
        if _model is None:
            V=mp.tasks.vision
            _model=V.PoseLandmarker.create_from_options(V.PoseLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=path),num_poses=2))
            atexit.register(_model.close)
        return _model.detect(mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb)).pose_landmarks

