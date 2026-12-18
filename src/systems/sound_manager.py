import os
import pygame


class SoundManager:
  """assets/sounds/ 内のBGM・効果音を安全に読み込んで再生するクラス"""

  def __init__(self, se_dir: str = "assets/sounds/se", bgm_dir: str = "assets/sounds/bgm"):
    self.se_dir = se_dir
    self.bgm_dir = bgm_dir
    self.se_cache: dict[str, pygame.mixer.Sound | None] = {}
    self.se_volume = 0.6
    self.bgm_volume = 0.4
    self.current_bgm: str | None = None

    # フォルダがなければ自動作成しておく
    os.makedirs(self.se_dir, exist_ok=True)
    os.makedirs(self.bgm_dir, exist_ok=True)

    # mixer がまだ初期化されていなければ安全に初期化
    if not pygame.mixer.get_init():
      try:
        pygame.mixer.init()
      except pygame.error:
        pass

  def _find_file(self, directory: str, name: str) -> str | None:
    """拡張子付きでも拡張子なしでもファイルを探す"""
    if not name:
      return None
    direct_path = os.path.join(directory, name)
    if os.path.isfile(direct_path):
      return direct_path
    for ext in (".wav", ".mp3", ".ogg"):
      p = os.path.join(directory, name + ext)
      if os.path.isfile(p):
        return p
    return None

  def play_se(self, name: str):
    """効果音を再生（ファイルがなければ何もしない）"""
    if not pygame.mixer.get_init() or not name:
      return
    if name not in self.se_cache:
      path = self._find_file(self.se_dir, name)
      if path:
        try:
          snd = pygame.mixer.Sound(path)
          snd.set_volume(self.se_volume)
          self.se_cache[name] = snd
        except pygame.error:
          self.se_cache[name] = None
      else:
        self.se_cache[name] = None

    snd = self.se_cache.get(name)
    if snd is not None:
      snd.play()

  def play_bgm(self, name: str, loops: int = -1):
    """BGMを再生（同じ曲なら再生し直さない）"""
    if not pygame.mixer.get_init() or not name:
      return
    if self.current_bgm == name:
      return
    path = self._find_file(self.bgm_dir, name)
    if not path:
      return
    try:
      pygame.mixer.music.load(path)
      pygame.mixer.music.set_volume(self.bgm_volume)
      pygame.mixer.music.play(loops)
      self.current_bgm = name
    except pygame.error:
      pass

  def stop_bgm(self):
    if pygame.mixer.get_init():
      pygame.mixer.music.stop()
      self.current_bgm = None
