import pygame
from src.settings import SCREEN_WIDTH, SCREEN_HEIGHT


class TitleUI:
  """タイトル画面（開始・図鑑・設定）"""

  DIFFICULTIES = ["Easy", "Normal", "Hard"]

  def __init__(self):
    self.mode = "main"  # "main" | "start" | "encyclopedia" | "settings"
    self.font_title = pygame.font.SysFont("meiryo", 48, bold=True)
    self.font_h2 = pygame.font.SysFont("meiryo", 26, bold=True)
    self.font_btn = pygame.font.SysFont("meiryo", 22, bold=True)
    self.font_text = pygame.font.SysFont("meiryo", 17)
    self.font_small = pygame.font.SysFont("meiryo", 15)

    # 開始設定（名前・難易度）
    self.player_name = "冒険者"
    self.diff_index = 1  # Normal

    # 設定（オーディオ音量）
    self.bgm_volume = 70
    self.se_volume = 80

    # メインボタンRect
    cx = SCREEN_WIDTH // 2
    self.btn_start = pygame.Rect(cx - 140, 290, 280, 60)
    self.btn_enc = pygame.Rect(cx - 140, 370, 280, 60)
    self.btn_set = pygame.Rect(cx - 140, 450, 280, 60)

    # 共通「戻る」ボタン
    self.btn_back = pygame.Rect(90, SCREEN_HEIGHT - 110, 150, 50)
    # 開始画面「出発」ボタン
    self.btn_go = pygame.Rect(cx - 130, 470, 260, 60)
    # 難易度切替ボタン
    self.btn_diff_prev = pygame.Rect(cx - 140, 370, 50, 46)
    self.btn_diff_next = pygame.Rect(cx + 90, 370, 50, 46)

    # 設定画面：音量スライダーバー（クリックで直感的に変更可能）
    self.bgm_bar = pygame.Rect(130, 225, 360, 18)
    self.se_bar = pygame.Rect(130, 315, 360, 18)

  def handle_event(self, event: pygame.event.Event) -> dict | None:
    if self.mode == "main":
      if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        if self.btn_start.collidepoint(event.pos):
          self.mode = "start"
        elif self.btn_enc.collidepoint(event.pos):
          self.mode = "encyclopedia"
        elif self.btn_set.collidepoint(event.pos):
          self.mode = "settings"
      elif event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
        self.mode = "start"

    elif self.mode == "start":
      if event.type == pygame.KEYDOWN:
        if event.key == pygame.K_ESCAPE:
          self.mode = "main"
        elif event.key == pygame.K_BACKSPACE:
          self.player_name = self.player_name[:-1]
        elif event.key == pygame.K_RETURN:
          return self._make_start_payload()
        elif event.key == pygame.K_LEFT:
          self.diff_index = (self.diff_index -
                             1) % len(self.DIFFICULTIES)
        elif event.key == pygame.K_RIGHT:
          self.diff_index = (self.diff_index +
                             1) % len(self.DIFFICULTIES)
        elif event.unicode and len(self.player_name) < 10 and event.unicode.isprintable():
          self.player_name += event.unicode
      elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        if self.btn_back.collidepoint(event.pos):
          self.mode = "main"
        elif self.btn_diff_prev.collidepoint(event.pos):
          self.diff_index = (self.diff_index -
                             1) % len(self.DIFFICULTIES)
        elif self.btn_diff_next.collidepoint(event.pos):
          self.diff_index = (self.diff_index +
                             1) % len(self.DIFFICULTIES)
        elif self.btn_go.collidepoint(event.pos):
          return self._make_start_payload()

    elif self.mode == "encyclopedia":
      if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
        self.mode = "main"
      elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        if self.btn_back.collidepoint(event.pos):
          self.mode = "main"

    elif self.mode == "settings":
      if event.type == pygame.KEYDOWN:
        if event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
          self.mode = "main"
        elif event.key == pygame.K_LEFT:
          self.bgm_volume = max(0, self.bgm_volume - 10)
        elif event.key == pygame.K_RIGHT:
          self.bgm_volume = min(100, self.bgm_volume + 10)
        elif event.key == pygame.K_a:
          self.se_volume = max(0, self.se_volume - 10)
        elif event.key == pygame.K_d:
          self.se_volume = min(100, self.se_volume + 10)
      elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
        if self.btn_back.collidepoint(event.pos):
          self.mode = "main"
        elif self.bgm_bar.inflate(10, 20).collidepoint(event.pos):
          ratio = (event.pos[0] - self.bgm_bar.x) / self.bgm_bar.w
          self.bgm_volume = int(
              max(0, min(100, round(ratio * 10) * 10)))
        elif self.se_bar.inflate(10, 20).collidepoint(event.pos):
          ratio = (event.pos[0] - self.se_bar.x) / self.se_bar.w
          self.se_volume = int(
              max(0, min(100, round(ratio * 10) * 10)))

    return None

  def _make_start_payload(self) -> dict:
    name = self.player_name.strip() or "冒険者"
    return {
        "name": name,
        "difficulty": self.DIFFICULTIES[self.diff_index],
        "bgm_volume": self.bgm_volume / 100.0,
        "se_volume": self.se_volume / 100.0,
    }

  def draw(self, surface: pygame.Surface, encyclopedia):
    surface.fill((232, 224, 190))
    frame = pygame.Rect(40, 35, SCREEN_WIDTH - 80, SCREEN_HEIGHT - 70)
    pygame.draw.rect(surface, (240, 235, 208), frame)
    pygame.draw.rect(surface, (30, 30, 30), frame, 3)

    if self.mode == "main":
      title = self.font_title.render(
          "ROGUELIKE PROTOTYPE", True, (30, 30, 30))
      surface.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, 165)))
      self._draw_button(surface, self.btn_start, "開始")
      self._draw_button(surface, self.btn_enc,
                        f"図鑑（{encyclopedia.total_count()}件）")
      self._draw_button(surface, self.btn_set, "設定")

    elif self.mode == "start":
      cx = SCREEN_WIDTH // 2
      hdr = self.font_h2.render("冒険の準備", True, (30, 30, 30))
      surface.blit(hdr, hdr.get_rect(center=(cx, 120)))

      name_lbl = self.font_text.render(
          "名前（Backspaceで削除）", True, (70, 70, 70))
      surface.blit(name_lbl, name_lbl.get_rect(center=(cx, 205)))
      input_rect = pygame.Rect(cx - 170, 225, 340, 54)
      pygame.draw.rect(surface, (255, 255, 255),
                       input_rect, border_radius=6)
      pygame.draw.rect(surface, (30, 30, 30),
                       input_rect, 2, border_radius=6)
      nt = self.font_btn.render(
          self.player_name + "_", True, (20, 20, 20))
      surface.blit(nt, nt.get_rect(center=input_rect.center))

      diff_lbl = self.font_text.render("難易度", True, (70, 70, 70))
      surface.blit(diff_lbl, diff_lbl.get_rect(center=(cx, 340)))
      self._draw_button(surface, self.btn_diff_prev, "<")
      self._draw_button(surface, self.btn_diff_next, ">")
      dt = self.font_btn.render(
          self.DIFFICULTIES[self.diff_index], True, (30, 30, 30))
      surface.blit(dt, dt.get_rect(center=(cx, 393)))

      self._draw_button(surface, self.btn_go, "出発する")
      self._draw_button(surface, self.btn_back, "戻る")

    elif self.mode == "encyclopedia":
      hdr = self.font_h2.render(
          f"図鑑（合計 {encyclopedia.total_count()} 件）", True, (30, 30, 30))
      surface.blit(hdr, (90, 75))
      labels = [
          ("weapons", "武器"),
          ("armors", "防具"),
          ("skills", "スキル"),
          ("items", "アイテム"),
          ("monsters", "モンスター"),
      ]
      y = 140
      for key, jp in labels:
        items = sorted(encyclopedia.data.get(key, set()))
        preview = "、".join(items[:6]) if items else "まだ記録なし"
        if len(items) > 6:
          preview += f" ...他{len(items) - 6}件"
        box = pygame.Rect(90, y, SCREEN_WIDTH - 180, 62)
        pygame.draw.rect(surface, (255, 255, 255), box, border_radius=6)
        pygame.draw.rect(surface, (60, 60, 60), box, 2, border_radius=6)
        txt = self.font_text.render(
            f"{jp}（{len(items)}） : {preview}", True, (30, 30, 30))
        surface.blit(txt, (box.x + 20, box.y + 18))
        y += 78
      self._draw_button(surface, self.btn_back, "戻る")

    elif self.mode == "settings":
      hdr = self.font_h2.render("設定", True, (30, 30, 30))
      surface.blit(hdr, (90, 68))

      # --- 左カラム：オーディオ設定 ---
      audio_box = pygame.Rect(90, 120, 440, 290)
      pygame.draw.rect(surface, (248, 245, 225),
                       audio_box, border_radius=8)
      pygame.draw.rect(surface, (50, 50, 50),
                       audio_box, 2, border_radius=8)
      surface.blit(self.font_btn.render(
          "オーディオ", True, (30, 30, 30)), (120, 138))

      self._draw_slider(surface, "BGM音量（クリック / ←→）",
                        self.bgm_bar, self.bgm_volume)
      self._draw_slider(surface, "SE音量（クリック / A・D）",
                        self.se_bar, self.se_volume)

      note = self.font_small.render(
          "※ BGM / SEファイル追加後に音量反映されます", True, (110, 110, 110))
      surface.blit(note, (120, 365))

      # --- 右カラム：操作キー一覧 ---
      key_box = pygame.Rect(570, 120, 620, 460)
      pygame.draw.rect(surface, (248, 245, 225), key_box, border_radius=8)
      pygame.draw.rect(surface, (50, 50, 50), key_box, 2, border_radius=8)
      surface.blit(self.font_btn.render(
          "キー操作一覧", True, (30, 30, 30)), (600, 138))

      keys_info = [
          ("移動", "W A S D / 矢印キー"),
          ("攻撃", "J / Z / Space"),
          ("回避", "Shift / K"),
          ("防御", "L / V"),
          ("武器切替", "Q"),
          ("調べる（宝箱・泉・階段）", "E / F"),
          ("インベントリ＆マップ", "I / Esc"),
      ]
      y = 190
      for action, bind in keys_info:
        row = pygame.Rect(600, y, 560, 44)
        pygame.draw.rect(surface, (255, 255, 255), row, border_radius=6)
        pygame.draw.rect(surface, (150, 150, 150),
                         row, 1, border_radius=6)
        surface.blit(self.font_text.render(
            action, True, (30, 30, 30)), (row.x + 16, row.y + 10))
        bt = self.font_text.render(bind, True, (30, 80, 140))
        surface.blit(bt, bt.get_rect(
            midright=(row.right - 16, row.centery)))
        y += 54

      self._draw_button(surface, self.btn_back, "戻る")

  def _draw_slider(self, surface: pygame.Surface, label: str, bar_rect: pygame.Rect, value: int):
    surface.blit(self.font_text.render(f"{label} : {value}%", True, (40, 40, 40)),
                 (bar_rect.x, bar_rect.y - 34))
    pygame.draw.rect(surface, (210, 210, 210), bar_rect, border_radius=9)
    fill_w = int(bar_rect.w * (value / 100.0))
    if fill_w > 0:
      fill_rect = pygame.Rect(bar_rect.x, bar_rect.y, fill_w, bar_rect.h)
      pygame.draw.rect(surface, (70, 165, 225),
                       fill_rect, border_radius=9)
    pygame.draw.rect(surface, (40, 40, 40), bar_rect, 2, border_radius=9)
    knob_x = bar_rect.x + fill_w
    pygame.draw.circle(surface, (255, 255, 255),
                       (knob_x, bar_rect.centery), 13)
    pygame.draw.circle(surface, (40, 40, 40),
                       (knob_x, bar_rect.centery), 13, 2)

  def _draw_button(self, surface: pygame.Surface, rect: pygame.Rect, label: str):
    pygame.draw.rect(surface, (255, 255, 255), rect, border_radius=8)
    pygame.draw.rect(surface, (30, 30, 30), rect, 2, border_radius=8)
    txt = self.font_btn.render(label, True, (25, 25, 25))
    surface.blit(txt, txt.get_rect(center=rect.center))
