import pygame
from src.settings import SCREEN_WIDTH, SCREEN_HEIGHT


class ResultUI:
  """ゲームクリア／ゲームオーバー共通リザルト画面"""

  def __init__(self):
    self.active = False
    self.is_clear = False
    self.player_name = "冒険者"
    self.reached_floor = 1
    self.level = 1
    self.acquired_skills: list[str] = []
    self.new_records: list[str] = []

    self.font_title = pygame.font.SysFont("meiryo", 42, bold=True)
    self.font_h2 = pygame.font.SysFont("meiryo", 26, bold=True)
    self.font_tab = pygame.font.SysFont("meiryo", 22, bold=True)
    self.font_text = pygame.font.SysFont("meiryo", 20)
    self.font_icon = pygame.font.SysFont("meiryo", 18, bold=True)

    self.btn_title = pygame.Rect(
        SCREEN_WIDTH - 270, SCREEN_HEIGHT - 96, 200, 48)

  def open(self, player_name: str, is_clear: bool, reached_floor: int,
           level: int, acquired_skills: list[str], new_records: list[str]):
    self.active = True
    self.player_name = player_name
    self.is_clear = is_clear
    self.reached_floor = reached_floor
    self.level = level
    self.acquired_skills = acquired_skills[:]
    self.new_records = new_records[:]

  def handle_event(self, event: pygame.event.Event) -> bool:
    """タイトルに戻るなら True を返す"""
    if not self.active:
      return False
    if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_ESCAPE):
      self.active = False
      return True
    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
      if self.btn_title.collidepoint(event.pos):
        self.active = False
        return True
    return False

  def draw(self, surface: pygame.Surface):
    if not self.active:
      return

    # 背景（ベージュ）＋外枠
    surface.fill((255, 255, 255))
    panel = pygame.Rect(60, 45, SCREEN_WIDTH - 120, SCREEN_HEIGHT - 90)
    pygame.draw.rect(surface, (232, 224, 188), panel)
    pygame.draw.rect(surface, (30, 30, 30), panel, 3)

    # 左上：「〇〇の冒険譚」
    title_txt = self.font_title.render(
        f"{self.player_name}の冒険譚", True, (20, 20, 20))
    surface.blit(title_txt, (115, 95))
    pygame.draw.line(surface, (185, 180, 155), (115, 165), (415, 165), 6)

    # 右上：1F - 2F - 3F（王冠付き）進捗アイコン
    floor_y = 128
    cx_list = [750, 880, 1010]
    active_col = (245, 195, 50) if self.is_clear else (65, 170, 225)
    inactive_col = (180, 190, 200)

    # 接続線（棒）を区間ごとに色分け
    line1_col = active_col if (
        self.is_clear or self.reached_floor >= 2) else inactive_col
    line2_col = active_col if (
        self.is_clear or self.reached_floor >= 3) else inactive_col
    pygame.draw.line(surface, line1_col,
                     (cx_list[0], floor_y), (cx_list[1], floor_y), 14)
    pygame.draw.line(surface, line2_col,
                     (cx_list[1], floor_y), (cx_list[2], floor_y), 14)

    for i, cx in enumerate(cx_list, start=1):
      reached = self.is_clear or (i <= self.reached_floor)
      col = active_col if reached else inactive_col
      pygame.draw.circle(surface, col, (cx, floor_y), 36)
      pygame.draw.circle(surface, (30, 40, 50), (cx, floor_y), 36, 3)
      label = "BOSS" if i == 3 else f"{i}F"
      ft = self.font_icon.render(label, True, (255, 255, 255))
      surface.blit(ft, ft.get_rect(center=(cx, floor_y)))
      if i == 3:
        # 王冠の簡易描画（クリア時は王冠も少し金色っぽく）
        crown_col = (245, 195, 50) if self.is_clear else (20, 20, 20)
        crown = [(cx - 22, floor_y - 32), (cx - 18, floor_y - 52), (cx - 8, floor_y - 40),
                 (cx, floor_y - 55), (cx + 8, floor_y - 40),
                 (cx + 18, floor_y - 52), (cx + 22, floor_y - 32)]
        pygame.draw.polygon(surface, crown_col, crown)
        if self.is_clear:
          pygame.draw.polygon(surface, (30, 40, 50), crown, 2)

    # 突破メッセージ
    status_str = "全階層を突破した！" if self.is_clear else f"第{self.reached_floor}層まで突破した"
    st_txt = self.font_h2.render(status_str, True, (20, 20, 20))
    surface.blit(st_txt, (720, 195))

    # 左下：「記録したデータ」タブ ＋ パネル
    tab_rect = pygame.Rect(115, 205, 260, 54)
    pygame.draw.rect(surface, (248, 245, 225), tab_rect)
    pygame.draw.rect(surface, (30, 30, 30), tab_rect, 2)
    tab_txt = self.font_tab.render("記録したデータ", True, (20, 20, 20))
    surface.blit(tab_txt, tab_txt.get_rect(center=tab_rect.center))

    left_box = pygame.Rect(115, 257, 460, 330)
    pygame.draw.rect(surface, (248, 245, 225), left_box)
    pygame.draw.rect(surface, (30, 30, 30), left_box, 2)

    ry = left_box.y + 22
    if self.new_records:
      for rec in self.new_records[:9]:
        surface.blit(self.font_text.render(
            f"・{rec}", True, (30, 30, 30)), (left_box.x + 24, ry))
        ry += 32
    else:
      surface.blit(self.font_text.render("新しい図鑑記録はありません", True, (110, 110, 110)),
                   (left_box.x + 24, ry))

    # 右下：Lv ＋ 獲得したスキル
    right_box = pygame.Rect(655, 257, 460, 330)
    pygame.draw.rect(surface, (248, 245, 225), right_box)
    pygame.draw.rect(surface, (30, 30, 30), right_box, 2)

    surface.blit(self.font_text.render(
        f"Lv {self.level}", True, (20, 20, 20)), (right_box.x + 24, right_box.y + 22))
    surface.blit(self.font_text.render("獲得したスキル", True,
                 (20, 20, 20)), (right_box.x + 24, right_box.y + 56))

    sy = right_box.y + 92
    if self.acquired_skills:
      for sk in self.acquired_skills[:7]:
        surface.blit(self.font_text.render(
            f"・{sk}", True, (30, 30, 30)), (right_box.x + 24, sy))
        sy += 30
    else:
      surface.blit(self.font_text.render(
          "・なし", True, (110, 110, 110)), (right_box.x + 24, sy))

    # タイトルへ戻るボタン
    pygame.draw.rect(surface, (255, 255, 255),
                     self.btn_title, border_radius=8)
    pygame.draw.rect(surface, (30, 30, 30),
                     self.btn_title, 2, border_radius=8)
    bt = self.font_text.render("タイトルへ戻る", True, (20, 20, 20))
    surface.blit(bt, bt.get_rect(center=self.btn_title.center))
