import os
import pygame


class AssetManager:
  """assets/images/ 内の画像を安全に読み込み・サイズ調整・キャッシュするクラス"""

  def __init__(self, base_dir: str = "assets/images"):
    self.base_dir = base_dir
    self.cache: dict[tuple[str, int, int], pygame.Surface | None] = {}
    # フォルダがなければ自動作成
    os.makedirs(self.base_dir, exist_ok=True)
    for sub in ("enemies", "weapons", "items", "tiles", "player"):
      os.makedirs(os.path.join(self.base_dir, sub), exist_ok=True)

  def _find_file(self, rel_path: str) -> str | None:
    if not rel_path:
      return None
    direct = os.path.join(self.base_dir, rel_path)
    if os.path.isfile(direct):
      return direct
    for ext in (".png", ".jpg", ".webp"):
      p = os.path.join(self.base_dir, rel_path + ext)
      if os.path.isfile(p):
        return p
    return None

  def get_image(self, rel_path: str | None, width: int, height: int) -> pygame.Surface | None:
    """指定サイズの画像を返す（なければ None を返すので仮描画にフォールバックできる）"""
    if not rel_path:
      return None
    key = (rel_path, width, height)
    if key not in self.cache:
      path = self._find_file(rel_path)
      if path:
        try:
          img = pygame.image.load(path).convert_alpha()
          img = pygame.transform.smoothscale(img, (width, height))
          self.cache[key] = img
        except pygame.error:
          self.cache[key] = None
      else:
        self.cache[key] = None
    return self.cache[key]
