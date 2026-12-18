import pygame
from src.settings import SCREEN_WIDTH, SCREEN_HEIGHT
from src.systems.asset_manager import AssetManager

_ASSETS = AssetManager()


class ChestUI:
  """マイクラのチェスト風UI（左：装備＆バックパック、右：宝箱4x5）"""

  def __init__(self):
    self.active = False
    self.room = None
    self.font_title = pygame.font.SysFont("meiryo", 22, bold=True)
    self.font_item = pygame.font.SysFont("meiryo", 15)
    self.font_btn = pygame.font.SysFont("meiryo", 24, bold=True)

    # カーソル: (section, row, col)
    # section 0 = 装備枠 (1x3)
    # section 1 = バックパック (3x3)
    # section 2 = 宝箱 (4x5)
    self.cursor_sec = 2
    self.cursor_r = 0
    self.cursor_c = 0

    self.held_item: dict | None = None
    self.confirm_rect = pygame.Rect(
        SCREEN_WIDTH // 2 - 110, SCREEN_HEIGHT - 108, 220, 56)

  def open(self, room):
    self.active = True
    self.room = room
    self.held_item = None
    self.cursor_sec = 2
    self.cursor_r = 0
    self.cursor_c = 0

  def close(self, inv_ui):
    if self.held_item is not None:
      if not self._put_back(inv_ui.backpack, 3, 3):
        if self.room is not None and hasattr(self.room, "chest_grid"):
          self._put_back(self.room.chest_grid, 4, 5)
      self.held_item = None
    self.active = False
    self.room = None

  def _put_back(self, grid, rows: int, cols: int) -> bool:
    for r in range(rows):
      for c in range(cols):
        if grid[r][c] is None:
          grid[r][c] = self.held_item
          return True
    return False

  def _get_slot_rect(self, sec: int, r: int, c: int) -> pygame.Rect:
    if sec == 0:
      size, gap = 74, 18
      return pygame.Rect(140 + c * (size + gap), 160, size, size)
    elif sec == 1:
      size, gap = 74, 8
      return pygame.Rect(150 + c * (size + gap), 275 + r * (size + gap), size, size)
    else:
      size, gap = 74, 8
      return pygame.Rect(685 + c * (size + gap), 160 + r * (size + gap), size, size)

  def _get_item(self, player, inv_ui, sec: int, r: int, c: int):
    if sec == 0:
      if c == 0:
        return inv_ui.armor_slot
      elif c == 1:
        w = player.weapon_slots[player.active_slot]
        return {"name": w.name, "type": "weapon", "obj": w} if w else None
      elif c == 2:
        other = 1 - player.active_slot
        w = player.weapon_slots[other]
        return {"name": w.name, "type": "weapon", "obj": w} if w else None
    elif sec == 1:
      return inv_ui.backpack[r][c]
    elif self.room is not None:
      return self.room.chest_grid[r][c]
    return None

  def _set_item(self, player, inv_ui, sec: int, r: int, c: int, item):
    if sec == 0:
      if c == 0:
        inv_ui.armor_slot = item
      elif c == 1:
        player.weapon_slots[player.active_slot] = item["obj"] if item and "obj" in item else None
      elif c == 2:
        other = 1 - player.active_slot
        player.weapon_slots[other] = item["obj"] if item and "obj" in item else None
    elif sec == 1:
      inv_ui.backpack[r][c] = item
    elif self.room is not None:
      self.room.chest_grid[r][c] = item

  def _get_item_image(self, item: dict | None, width: int, height: int) -> pygame.Surface | None:
    if not item:
      return None
    itype = item.get("type", "")
    if itype == "weapon" and "obj" in item:
      w = item["obj"]
      tex = getattr(w, "texture_path", "") or f"weapons/{w.id}.png"
      return _ASSETS.get_image(tex, width, height)
    item_id = item.get("id", "")
    if item_id:
      return _ASSETS.get_image(f"items/{item_id}.png", width, height)
    return None

  def _interact(self, player, inv_ui, encyclopedia):
    current = self._get_item(
        player, inv_ui, self.cursor_sec, self.cursor_r, self.cursor_c)
    if self.held_item is None:
      if current is not None:
        self.held_item = current
        self._set_item(player, inv_ui, self.cursor_sec,
                       self.cursor_r, self.cursor_c, None)
    else:
      if self.cursor_sec == 0:
        held_type = self.held_item.get("type", "")
        if self.cursor_c == 0 and held_type != "armor":
          return
        if self.cursor_c in (1, 2) and held_type != "weapon":
          return

      if self.cursor_sec in (0, 1):
        self._unlock_encyclopedia(self.held_item, encyclopedia)
      self._set_item(player, inv_ui, self.cursor_sec,
                     self.cursor_r, self.cursor_c, self.held_item)
      self.held_item = current

  def _unlock_encyclopedia(self, item: dict, encyclopedia):
    itype = item.get("type", "")
    if itype == "weapon" and "obj" in item:
      encyclopedia.unlock("weapons", item["obj"].id)
    elif itype == "armor":
      encyclopedia.unlock("armors", item.get("id", item.get("name", "")))
    elif itype == "item":
      encyclopedia.unlock("items", item.get("id", item.get("name", "")))

  def handle_event(self, event: pygame.event.Event, player, inv_ui, encyclopedia):
    if not self.active or self.room is None:
      return

    if event.type == pygame.KEYDOWN:
      if event.key in (pygame.K_ESCAPE, pygame.K_i, pygame.K_e, pygame.K_f):
        self.close(inv_ui)
      elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
        self._interact(player, inv_ui, encyclopedia)
      elif event.key in (pygame.K_a, pygame.K_LEFT):
        if self.cursor_sec == 2 and self.cursor_c == 0:
          if self.cursor_r == 0:
            self.cursor_sec = 0
            self.cursor_c = 2
          else:
            self.cursor_sec = 1
            self.cursor_r = min(2, self.cursor_r - 1)
            self.cursor_c = 2
        else:
          self.cursor_c = max(0, self.cursor_c - 1)
      elif event.key in (pygame.K_d, pygame.K_RIGHT):
        if self.cursor_sec in (0, 1) and self.cursor_c == 2:
          self.cursor_r = 0 if self.cursor_sec == 0 else min(
              3, self.cursor_r + 1)
          self.cursor_sec = 2
          self.cursor_c = 0
        else:
          max_c = 4 if self.cursor_sec == 2 else 2
          self.cursor_c = min(max_c, self.cursor_c + 1)
      elif event.key in (pygame.K_w, pygame.K_UP):
        if self.cursor_sec == 1 and self.cursor_r == 0:
          self.cursor_sec = 0
        elif self.cursor_sec == 1 and self.cursor_r > 0:
          self.cursor_r -= 1
        elif self.cursor_sec == 2 and self.cursor_r > 0:
          self.cursor_r -= 1
      elif event.key in (pygame.K_s, pygame.K_DOWN):
        if self.cursor_sec == 0:
          self.cursor_sec = 1
          self.cursor_r = 0
        elif self.cursor_sec == 1 and self.cursor_r < 2:
          self.cursor_r += 1
        elif self.cursor_sec == 2 and self.cursor_r < 3:
          self.cursor_r += 1

    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
      pos = event.pos
      if self.confirm_rect.collidepoint(pos):
        self.close(inv_ui)
        return

      for c in range(3):
        if self._get_slot_rect(0, 0, c).collidepoint(pos):
          self.cursor_sec, self.cursor_r, self.cursor_c = 0, 0, c
          self._interact(player, inv_ui, encyclopedia)
          return
      for r in range(3):
        for c in range(3):
          if self._get_slot_rect(1, r, c).collidepoint(pos):
            self.cursor_sec, self.cursor_r, self.cursor_c = 1, r, c
            self._interact(player, inv_ui, encyclopedia)
            return
      for r in range(4):
        for c in range(5):
          if self._get_slot_rect(2, r, c).collidepoint(pos):
            self.cursor_sec, self.cursor_r, self.cursor_c = 2, r, c
            self._interact(player, inv_ui, encyclopedia)
            return

  def draw(self, surface: pygame.Surface, player, inv_ui):
    if not self.active or self.room is None:
      return

    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((40, 40, 40, 175))
    surface.blit(overlay, (0, 0))

    left_panel = pygame.Rect(85, 65, 495, 515)
    pygame.draw.rect(surface, (232, 224, 190), left_panel)
    pygame.draw.rect(surface, (30, 30, 30), left_panel, 3)

    pygame.draw.line(surface, (185, 180, 155), (125, 115), (540, 115), 5)

    labels = ["防具", "武器1", "武器2"]
    for c in range(3):
      rect = self._get_slot_rect(0, 0, c)
      self._draw_slot(
          surface, rect, self._get_item(
              player, inv_ui, 0, 0, c), labels[c],
          is_selected=(self.cursor_sec == 0 and self.cursor_c == c)
      )

    for r in range(3):
      for c in range(3):
        rect = self._get_slot_rect(1, r, c)
        self._draw_slot(
            surface, rect, inv_ui.backpack[r][c], "",
            is_selected=(self.cursor_sec ==
                         1 and self.cursor_r == r and self.cursor_c == c)
        )

    right_panel = pygame.Rect(645, 115, 490, 420)
    pygame.draw.rect(surface, (125, 125, 125), right_panel)
    chest_title = self.font_title.render("宝箱", True, (255, 255, 255))
    surface.blit(chest_title, (685, 124))

    for r in range(4):
      for c in range(5):
        rect = self._get_slot_rect(2, r, c)
        self._draw_slot(
            surface, rect, self.room.chest_grid[r][c], "",
            is_selected=(self.cursor_sec ==
                         2 and self.cursor_r == r and self.cursor_c == c)
        )

    pygame.draw.rect(surface, (110, 110, 110),
                     self.confirm_rect, border_radius=12)
    pygame.draw.rect(surface, (70, 70, 70),
                     self.confirm_rect, 2, border_radius=12)
    btn_txt = self.font_btn.render("確認", True, (255, 255, 255))
    surface.blit(btn_txt, btn_txt.get_rect(center=self.confirm_rect.center))

    if self.held_item is not None:
      crect = self._get_slot_rect(
          self.cursor_sec, self.cursor_r, self.cursor_c)
      badge = pygame.Rect(crect.right - 20, crect.top - 10, 70, 28)
      pygame.draw.rect(surface, (255, 250, 190), badge, border_radius=6)
      pygame.draw.rect(surface, (50, 50, 50), badge, 2, border_radius=6)
      ht = self.font_item.render(
          self.held_item["name"][:4], True, (20, 20, 20))
      surface.blit(ht, ht.get_rect(center=badge.center))

  def _draw_slot(self, surface: pygame.Surface, rect: pygame.Rect, item, label: str, is_selected: bool):
    pygame.draw.rect(surface, (255, 255, 255), rect)
    border_col = (240, 170, 30) if is_selected else (30, 30, 30)
    pygame.draw.rect(surface, border_col, rect, 4 if is_selected else 2)

    if label:
      lt = self.font_item.render(label, True, (110, 110, 110))
      surface.blit(lt, lt.get_rect(
          midbottom=(rect.centerx, rect.top - 2)))

    if item:
      img = self._get_item_image(item, rect.w - 14, rect.h - 14)
      if img is not None:
        surface.blit(img, img.get_rect(center=rect.center))
      else:
        name = item.get("name", "")[:4]
        it = self.font_item.render(name, True, (20, 20, 20))
        surface.blit(it, it.get_rect(center=rect.center))
