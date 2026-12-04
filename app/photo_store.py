"""가계부·메모 사진의 원본 (2026-12부터): 화면이 줄이지 않은 원본 파일을 보기용 JPEG·썸네일과 함께 올리면
{사진 폴더}/{id}_o에 그대로 두고, 이름·형식·크기는 DB(orig_name·orig_type·orig_size)에 둠.
크게 보기에서 확대할 때 원본을 띄우고, 받기는 원본을 원래 이름으로 줌. 그전에 올린 사진은 원본이 없어 보기용 JPEG를 줌
"""
import os
import re

ORIG_BYTES = 30 * 1024 * 1024      # 원본 한 장 (휴대폰 사진은 보통 3~10MB)
NAME_MAX = 120
# 받기·보기에서 그 형식 그대로 보낼 것. 나머지(svg 등)는 내려받기만 되게 application/octet-stream
IMAGE_TYPES = {
    'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp', 'image/gif': '.gif', 'image/heic': '.heic',
    'image/heif': '.heif', 'image/avif': '.avif', 'image/bmp': '.bmp', 'image/tiff': '.tif', 'image/x-adobe-dng': '.dng',
}
_BAD_NAME = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|]')


def clean_type(mime):
    t = (mime or '').split(';')[0].strip().lower()
    return t if t in IMAGE_TYPES else 'application/octet-stream'


def clean_name(name):
    """파일 이름에서 경로·쓸 수 없는 글자를 뺌 (없으면 '')"""
    n = _BAD_NAME.sub('_', (name or '').strip()).strip(' .')
    if len(n) > NAME_MAX:
        stem, ext = os.path.splitext(n)
        n = stem[:NAME_MAX - len(ext[:10])] + ext[:10]
    return n


def download_name(name, mime, fallback):
    """받을 때 쓸 이름: 올린 이름(확장자가 없으면 형식에 맞게 붙임), 없으면 fallback"""
    n = clean_name(name) or fallback
    if not os.path.splitext(n)[1]:
        n += IMAGE_TYPES.get(mime, '')
    return n


def orig_path(photo_dir, photo_id):
    return os.path.join(photo_dir, f'{int(photo_id)}_o')


def write_files(pairs):
    """[(경로, 바이트)]를 하나씩 .tmp로 쓰고 바꿔 넣음. 하나라도 못 쓰면 쓴 것을 지우고 OSError"""
    try:
        for path, data in pairs:
            with open(path + '.tmp', 'wb') as f:
                f.write(data)
            os.replace(path + '.tmp', path)
    except OSError:
        remove_files([p for p, _ in pairs] + [p + '.tmp' for p, _ in pairs])
        raise


def remove_files(paths):
    for p in paths:
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
