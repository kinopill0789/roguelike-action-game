import pygame
from src.settings import SCREEN_WIDTH, SCREEN_HEIGHT
from src.systems.asset_manager import AssetManager

_ASSETS = AssetManager()

ROOM_ICONS = {
    "boss": "☠",
    "monster": "敵",
    "treasure": "箱",
    "heal": "泉",
    "entrance": "",
    "empty": "",
}

CARD_TO_SKILL_ID = {
    "hp_up_card": "hp_up",
    "atk_up_card": "atk_up",
    "speed_up_card": "speed_up",
    "fireball_card": "fireball",
    "spin_slash_card": "spin_slash",
    "meteor_strike_card": "meteor_strike",
}

class InventoryMapUI:
  def _resolve_card_skill_id(self, item: dict) -> str:
    item_id = item.get("id", "")
    if item_id in CARD_TO_SKILL_ID:
      return CARD_TO_SKILL_ID[item_id]
    if item_id.endswith("_card"):
      return item_id[:-5]
    return ""

  def consume_selected_skill_card(self) -> str:
    if self.cursor_sec != 1:
      return ""
    item = self.backpack[self.cursor_r][self.cursor_c]
    if not item or item.get("effect_id") != "skill_level":
      return ""
    sid = self._resolve_card_skill_id(item)
    if not sid:
      return ""
    self.backpack[self.cursor_r][self.cursor_c] = None
    return sid

  def __init__(self):
    self.active = False
    self.font_title = pygame.font.SysFont("meiryo", 26, bold=True)
    self.font_item = pygame.font.SysFont("meiryo", 16)
    self.font_icon = pygame.font.SysFont("meiryo", 18, bold=True)

    self.cursor_sec = 1
    self.cursor_r = 0
    self.cursor_c = 0

    self.held_item: dict | None = None
    self.armor_slot: dict | None = {
        "id": "safety_shoes",
        "name": "安全靴",
        "type": "armor",
        "effect_id": "feet_protect",
    }
    self.backpack: list[list[dict | None]] = [
        [None for _ in range(3)] for _ in range(3)]
    self.backpack[1][2] = {"name": "回復薬", "type": "item", "id": "potion"}

    self.status_msg = ""
    self.status_timer = 0.0

    self.pending_use_events: list[dict] = []
    self.status_msg = ""
    self.status_timer = 0.0
    self.skill_levels: dict[str, int] = {}
    self.pending_use_events: list[dict] = []

  def toggle(self, player):
    self.active = not self.active
    if not self.active and self.held_item is not None:
      self._put_back_held_item()

  def _put_back_held_item(self):
    for r in range(3):
      for c in range(3):
        if self.backpack[r][c] is None:
          self.backpack[r][c] = self.held_item
          self.held_item = None
          return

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

  def count_potions(self) -> int:
    count = 0
    for r in range(3):
      for c in range(3):
        item = self.backpack[r][c]
        if item and (item.get("id") == "potion" or item.get("name") == "回復薬"):
          count += 1
    return count

  def consume_resurrection_charm(self) -> bool:
    for r in range(3):
      for c in range(3):
        item = self.backpack[r][c]
        if item and (
            item.get("effect_id") == "resurrection"
            or item.get("id") == "lucky_charm"
        ):
          self.backpack[r][c] = None
          return True
    return False

  def has_one_shield(self) -> bool:
    armor = self.armor_slot
    if not armor:
      return False
    return (
        armor.get("effect_id") == "one_shield"
        or armor.get("id") == "mirror_shield"
    )

  def consume_one_shield(self) -> bool:
    if self.has_one_shield():
      self.armor_slot = None
      return True
    return False

  def use_potion_shortcut(self, player) -> str:
    if player.hp >= player.max_hp:
      return "HPはすでに満タンだ！"
    for r in range(3):
      for c in range(3):
        item = self.backpack[r][c]
        if item and (item.get("id") == "potion" or item.get("name") == "回復薬"):
          heal = max(1, int(player.max_hp * 0.45))
          player.hp = min(player.max_hp, player.hp + heal)
          self.backpack[r][c] = None
          return f"回復薬を使った！ HP +{heal}"
    return "回復薬を持っていない！"

  def _use_selected_slot(self, player):
    if self.cursor_sec != 1:
      return
    item = self.backpack[self.cursor_r][self.cursor_c]
    if not item:
      return

    item_id = item.get("id", "")
    effect_id = item.get("effect_id", "")

    # 1. 既存の回復薬
    if item_id == "potion" or item.get("name") == "回復薬":
      if player.hp >= player.max_hp:
        self.status_msg = "HPはすでに満タンだ！"
        self.status_timer = 1.5
        return
      heal = max(1, int(player.max_hp * 0.45))
      player.hp = min(player.max_hp, player.hp + heal)
      self.backpack[self.cursor_r][self.cursor_c] = None
      self.status_msg = f"回復薬を使った！ HP +{heal}"
      self.status_timer = 1.5
      return

    # 2. items.json の回復ポーション（potion_s / potion_l）
    if effect_id == "heal_hp":
      if player.hp >= player.max_hp:
        self.status_msg = "HPはすでに満タンだ！"
        self.status_timer = 1.5
        return
      heal = max(1, int(float(item.get("value", 40))))
      player.hp = min(player.max_hp, player.hp + heal)
      self.backpack[self.cursor_r][self.cursor_c] = None
      self.status_msg = f"{item.get('name', 'ポーション')}を使った！ HP +{heal}"
      self.status_timer = 1.5
      return

    # 3. スキルカード（main.py 側でスキル習得/強化＋インベントリを閉じる）
    if effect_id == "skill_level":
      sid = self._resolve_card_skill_id(item)
      if not sid:
        self.status_msg = "対応するスキルが見つからない！"
        self.status_timer = 1.5
        return
      self.backpack[self.cursor_r][self.cursor_c] = None
      self.pending_use_events.append({"kind": "skill_card", "skill_id": sid})
      return

    # 4. 携帯爆弾（main.py 側で敵へ範囲ダメージ＋インベントリを閉じる）
    if effect_id == "throw_bomb" or item_id == "bomb":
      dmg = max(1, int(float(item.get("value", 45))))
      self.backpack[self.cursor_r][self.cursor_c] = None
      self.pending_use_events.append({"kind": "bomb", "damage": dmg})
      return

    if effect_id == "consumab_atk" or item_id == "oven":
      mult = float(item.get("value", 1.3))
      self.backpack[self.cursor_r][self.cursor_c] = None
      self.pending_use_events.append({
          "kind": "weapon_buff",
          "mult": mult,
          "duration": 90.0,
          "name": item.get("name", "オーブン"),
      })
      return

    self.status_msg = f"{item.get('name', 'アイテム')} はここでは使えない"
    self.status_timer = 1.5

  def _get_slot_rect(self, sec: int, r: int, c: int) -> pygame.Rect:
    panel_x = 90
    if sec == 0:
      size = 76
      gap = 20
      x = panel_x + 70 + c * (size + gap)
      y = 130
      return pygame.Rect(x, y, size, size)
    else:
      size = 76
      gap = 10
      x = panel_x + 80 + c * (size + gap)
      y = 260 + r * (size + gap)
      return pygame.Rect(x, y, size, size)

  def _get_slot_item(self, player, sec: int, r: int, c: int):
    if sec == 0:
      if c == 0:
        return self.armor_slot
      elif c == 1:
        w = player.weapon_slots[player.active_slot]
        return {"name": w.name, "type": "weapon", "obj": w} if w else None
      elif c == 2:
        other = 1 - player.active_slot
        w = player.weapon_slots[other]
        return {"name": w.name, "type": "weapon", "obj": w} if w else None
    return self.backpack[r][c]

  def _set_slot_item(self, player, sec: int, r: int, c: int, item):
    if sec == 0:
      if c == 0:
        self.armor_slot = item
      elif c == 1:
        player.weapon_slots[player.active_slot] = item["obj"] if item and "obj" in item else None
      elif c == 2:
        other = 1 - player.active_slot
        player.weapon_slots[other] = item["obj"] if item and "obj" in item else None
    else:
      self.backpack[r][c] = item

  def _interact_slot(self, player):
    current = self._get_slot_item(
        player, self.cursor_sec, self.cursor_r, self.cursor_c)
    if self.held_item is None:
      if current is not None:
        self.held_item = current
        self._set_slot_item(player, self.cursor_sec,
                            self.cursor_r, self.cursor_c, None)
    else:
      if self.cursor_sec == 0:
        held_type = self.held_item.get("type", "")
        if self.cursor_c == 0 and held_type != "armor":
          return
        if self.cursor_c in (1, 2) and held_type != "weapon":
          return

      self._set_slot_item(player, self.cursor_sec,
                          self.cursor_r, self.cursor_c, self.held_item)
      self.held_item = current

  def handle_event(self, event: pygame.event.Event, player):
    if not self.active:
      return

    if event.type == pygame.KEYDOWN:
      if event.key in (pygame.K_a, pygame.K_LEFT):
        self.cursor_c = (self.cursor_c - 1) % 3
      elif event.key in (pygame.K_d, pygame.K_RIGHT):
        self.cursor_c = (self.cursor_c + 1) % 3
      elif event.key in (pygame.K_w, pygame.K_UP):
        if self.cursor_sec == 1 and self.cursor_r == 0:
          self.cursor_sec = 0
        elif self.cursor_sec == 1:
          self.cursor_r -= 1
      elif event.key in (pygame.K_s, pygame.K_DOWN):
        if self.cursor_sec == 0:
          self.cursor_sec = 1
          self.cursor_r = 0
        elif self.cursor_r < 2:
          self.cursor_r += 1
      elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
        self._interact_slot(player)
      elif event.key == pygame.K_u:
        self._use_selected_slot(player)

    elif event.type == pygame.MOUSEBUTTONDOWN:
      pos = event.pos
      if event.button == 1:
        for c in range(3):
          if self._get_slot_rect(0, 0, c).collidepoint(pos):
            self.cursor_sec, self.cursor_r, self.cursor_c = 0, 0, c
            self._interact_slot(player)
            return
        for r in range(3):
          for c in range(3):
            if self._get_slot_rect(1, r, c).collidepoint(pos):
              self.cursor_sec, self.cursor_r, self.cursor_c = 1, r, c
              self._interact_slot(player)
              return
      elif event.button == 3:
        for r in range(3):
          for c in range(3):
            if self._get_slot_rect(1, r, c).collidepoint(pos):
              self.cursor_sec, self.cursor_r, self.cursor_c = 1, r, c
              self._use_selected_slot(player)
              return

  def draw(self, surface: pygame.Surface, player, rooms: list, current_room, current_floor: int = 1):
    if not self.active:
      return

    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 140))
    surface.blit(overlay, (0, 0))

    panel_rect = pygame.Rect(
        70, 55, SCREEN_WIDTH - 140, SCREEN_HEIGHT - 110)
    pygame.draw.rect(surface, (232, 234, 212), panel_rect)
    pygame.draw.rect(surface, (40, 40, 40), panel_rect, 3)

    hdr = self.font_title.render("インベントリ", True, (40, 40, 40))
    surface.blit(hdr, (160, 74))

    hint = self.font_item.render(
        "Enter/左クリック：入替   U/右クリック：使う   I/Esc：閉じる", True, (90, 90, 90))
    surface.blit(hint, (105, 560))

    if self.status_timer > 0 and self.status_msg:
      self.status_timer -= 1 / 60.0
      st = self.font_item.render(self.status_msg, True, (40, 140, 60))
      surface.blit(st, (160, 530))

    labels = ["防具", "武器1", "武器2"]
    for c in range(3):
      rect = self._get_slot_rect(0, 0, c)
      self._draw_slot(surface, rect, self._get_slot_item(player, 0, 0, c), labels[c],
                      is_selected=(self.cursor_sec == 0 and self.cursor_c == c))

    for r in range(3):
      for c in range(3):
        rect = self._get_slot_rect(1, r, c)
        self._draw_slot(surface, rect, self.backpack[r][c], "",
                        is_selected=(self.cursor_sec == 1 and self.cursor_r == r and self.cursor_c == c))

    right_box = pygame.Rect(620, 110, 520, 470)
    pygame.draw.rect(surface, (255, 255, 255), right_box)
    pygame.draw.rect(surface, (50, 100, 125), right_box, 3)

    floor_y = 185
    cx_list = [750, 880, 1010]
    pygame.draw.line(surface, (110, 140, 160),
                     (cx_list[0], floor_y), (cx_list[2], floor_y), 10)
    for i, cx in enumerate(cx_list, start=1):
      col = (120, 120, 120) if i > current_floor else (70, 170, 225)
      pygame.draw.circle(surface, col, (cx, floor_y), 32)
      pygame.draw.circle(surface, (30, 30, 30), (cx, floor_y), 32, 3)
      ft = self.font_icon.render(f"{i}F", True, (255, 255, 255))
      surface.blit(ft, ft.get_rect(center=(cx, floor_y)))

    map_area = pygame.Rect(660, 255, 440, 290)
    pygame.draw.rect(surface, (245, 245, 245), map_area)
    pygame.draw.rect(surface, (120, 120, 120), map_area, 2)
    self._draw_minimap(surface, map_area, rooms, current_room)

    if self.held_item is not None:
      crect = self._get_slot_rect(
          self.cursor_sec, self.cursor_r, self.cursor_c)
      badge = pygame.Rect(crect.right - 20, crect.top - 10, 64, 30)
      pygame.draw.rect(surface, (255, 250, 190), badge, border_radius=6)
      pygame.draw.rect(surface, (50, 50, 50), badge, 2, border_radius=6)
      ht = self.font_item.render(
          self.held_item["name"][:4], True, (20, 20, 20))
      surface.blit(ht, ht.get_rect(center=badge.center))

  def _draw_slot(self, surface: pygame.Surface, rect: pygame.Rect, item, label: str, is_selected: bool):
    pygame.draw.rect(surface, (255, 255, 255), rect)
    border_col = (240, 170, 30) if is_selected else (50, 50, 50)
    border_w = 4 if is_selected else 2
    pygame.draw.rect(surface, border_col, rect, border_w)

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

  def _draw_minimap(self, surface: pygame.Surface, area: pygame.Rect, rooms: list, current_room):
    visited = [r for r in rooms if r.visited or r is current_room]
    if not visited:
      return

    cell_w, cell_h = 54, 42
    gap_x, gap_y = 66, 54
    center_x, center_y = area.centerx, area.centery

    for r in visited:
      dx = r.gx - current_room.gx
      dy = r.gy - current_room.gy
      rx = center_x + dx * gap_x - cell_w // 2
      ry = center_y + dy * gap_y - cell_h // 2
      rect = pygame.Rect(rx, ry, cell_w, cell_h)
      if not area.contains(rect):
        continue

      pygame.draw.rect(surface, (255, 255, 255), rect, border_radius=6)
      is_cur = (r is current_room)
      pygame.draw.rect(surface, (30, 30, 30), rect,
                       4 if is_cur else 2, border_radius=6)

      dot_r = 3
      if "N" in r.neighbors:
        pygame.draw.circle(surface, (60, 60, 60),
                           (rect.centerx, rect.top - 4), dot_r)
      if "S" in r.neighbors:
        pygame.draw.circle(surface, (60, 60, 60),
                           (rect.centerx, rect.bottom + 4), dot_r)
      if "W" in r.neighbors:
        pygame.draw.circle(surface, (60, 60, 60),
                           (rect.left - 4, rect.centery), dot_r)
      if "E" in r.neighbors:
        pygame.draw.circle(surface, (60, 60, 60),
                           (rect.right + 4, rect.centery), dot_r)

      icon = ROOM_ICONS.get(r.room_type, "")
      if icon:
        txt = self.font_icon.render(icon, True, (40, 40, 40))
        surface.blit(txt, txt.get_rect(center=rect.center))
