import io, warnings, cv2, numpy as np
from PIL import Image, ImageOps
MAX_BYTES=8*1024*1024
TYPES={"image/jpeg":"JPEG","image/png":"PNG","image/webp":"WEBP"}
class ImageError(ValueError):
    def __init__(s,msg,status=422): super().__init__(msg); s.status=status
def load_image(data:bytes,mime:str):
    if not data: raise ImageError("The file is empty")
    if len(data)>MAX_BYTES: raise ImageError("Image exceeds 8 MB",413)
    if mime not in TYPES: raise ImageError("Use JPEG, PNG or WebP",415)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            im=Image.open(io.BytesIO(data))
            if im.format!=TYPES[mime]: raise ImageError("Content does not match the declared type",415)
            w,h=im.size
            if min(w,h)<256 or w*h>40_000_000: raise ImageError("Need at least 256 px per side and at most 40 MP")
            im=ImageOps.exif_transpose(im).convert("RGB")
    except ImageError: raise
    except Exception: raise ImageError("The image is corrupt or unreadable")
    im.thumbnail((1280,1280))
    rgb=np.array(im); g=cv2.cvtColor(rgb,cv2.COLOR_RGB2GRAY); notes=[]
    if g.mean()<50: notes.append("Image is very dark")
    if g.mean()>215: notes.append("Image is very bright")
    if cv2.Laplacian(g,cv2.CV_64F).var()<40: notes.append("Image may be blurred")
    return rgb,notes
