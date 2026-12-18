import json
import os
import random
import pygame
from src.settings import SCREEN_WIDTH, SCREEN_HEIGHT

RARITY_COLORS = {
    "normal": (80, 200, 120),   # 緑
    "ノーマル": (80, 200, 120),
    "rare": (70, 160, 235),     # 青
    "レア": (70, 160, 235),
    "legend": (160, 70, 180),   # 紫
    "レジェンド": (160, 70, 180),
}


def load_skills_data(json_path: str = "data/skills.json") -> list[dict]:
  if not os.path.exists(json_path):
    return [
        {"id": "hp_up", "name": "生命力強化", "category": "passive",
            "rarity": "Normal", "power": 25, "description": "最大HPが25上がり回復する"},
        {"id": "atk_up", "name": "筋力強化", "category": "passive",
            "rarity": "Normal", "power": 4, "description": "基礎攻撃力が4上昇する"},
        {"id": "spin_slash", "name": "回転斬り", "category": "active",
            "rarity": "Rare", "power": 25, "description": "周囲を薙ぎ払う技"},
        {"id": "vampire_fang", "name": "吸血の極意", "category": "passive",
            "rarity": "Legend", "power": 5, "description": "敵撃破時にHP5回復"},
    ]
  with open(json_path, "r", encoding="utf-8") as f:
    return json.load(f)


class LevelUpPopup:
  def __init__(self, skills_data: list[dict]):
    self.skills_data = skills_data
    self.active = False
    self.choices: list[dict] = []
    self.selected_idx = 0
    self.rerolled = False

    self.font_title = pygame.font.SysFont("meiryo", 38, bold=True)
    self.font_sub = pygame.font.SysFont("meiryo", 22)
    self.font_card = pygame.font.SysFont("meiryo", 20)

    # ボタンRect
    self.reroll_rect = pygame.Rect(
        SCREEN_WIDTH // 2 - 220, SCREEN_HEIGHT - 110, 180, 56)
    self.confirm_rect = pygame.Rect(
        SCREEN_WIDTH // 2 + 40, SCREEN_HEIGHT - 110, 180, 56)

  def open(self):
    self.active = True
    self.rerolled = False
    self.selected_idx = 0
    self._roll_choices()

  def _roll_choices(self):
    pool = self.skills_data.copy()
    random.shuffle(pool)
    self.choices = pool[:3]

  def _get_card_rect(self, i: int) -> pygame.Rect:
    card_w, card_h = 260, 340
    gap = 50
    total_w = card_w * 3 + gap * 2
    start_x = (SCREEN_WIDTH - total_w) // 2
    y = 190
    return pygame.Rect(start_x + i * (card_w + gap), y, card_w, card_h)

  def handle_event(self, event: pygame.event.Event) -> dict | None:
    """決定されたら選ばれたスキルdictを返す"""
    if not self.active:
      return None

    if event.type == pygame.KEYDOWN:
      if event.key in (pygame.K_a, pygame.K_LEFT):
        self.selected_idx = (self.selected_idx - 1) % len(self.choices)
      elif event.key in (pygame.K_d, pygame.K_RIGHT):
        self.selected_idx = (self.selected_idx + 1) % len(self.choices)
      elif event.key == pygame.K_r and not self.rerolled:
        self.rerolled = True
        self._roll_choices()
      elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
        chosen = self.choices[self.selected_idx]
        self.active = False
        return chosen

    if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
      pos = event.pos
      for i in range(len(self.choices)):
        if self._get_card_rect(i).collidepoint(pos):
          self.selected_idx = i
      if self.reroll_rect.collidepoint(pos) and not self.rerolled:
        self.rerolled = True
        self._roll_choices()
      if self.confirm_rect.collidepoint(pos):
        chosen = self.choices[self.selected_idx]
        self.active = False
        return chosen
    return None

  def draw(self, surface: pygame.Surface):
    if not self.active:
      return

    # 半透明オーバーレイ
    overlay = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
    overlay.fill((0, 0, 0, 170))
    surface.blit(overlay, (0, 0))

    # タイトル
    title = self.font_title.render("レベルアップ！", True, (255, 225, 60))
    sub = self.font_sub.render(
        "スキルを一つ選んでください（←/→・クリックで選択 / Enterで決定）", True, (240, 240, 240))
    surface.blit(title, title.get_rect(center=(SCREEN_WIDTH // 2, 85)))
    surface.blit(sub, sub.get_rect(center=(SCREEN_WIDTH // 2, 135)))

    # 3枚のカード
    for i, skill in enumerate(self.choices):
      rect = self._get_card_rect(i)
      rarity = str(skill.get("rarity", "Normal")).strip()
      color = RARITY_COLORS.get(
          rarity.lower(), RARITY_COLORS.get(rarity, (100, 180, 100)))

      pygame.draw.rect(surface, color, rect, border_radius=16)
      border_color = (255, 255, 80) if i == self.selected_idx else (
          255, 255, 255)
      border_w = 5 if i == self.selected_idx else 2
      pygame.draw.rect(surface, border_color, rect,
                       width=border_w, border_radius=16)

      r_txt = self.font_card.render(rarity, True, (255, 255, 255))
      n_txt = self.font_sub.render(
          skill.get("name", ""), True, (255, 255, 255))
      d_txt = self.font_card.render(str(skill.get("description", ""))[
                                    :14], True, (245, 245, 245))
      surface.blit(r_txt, r_txt.get_rect(
          center=(rect.centerx, rect.top + 40)))
      surface.blit(n_txt, n_txt.get_rect(
          center=(rect.centerx, rect.top + 110)))
      surface.blit(d_txt, d_txt.get_rect(
          center=(rect.centerx, rect.top + 220)))

    # リロールボタン（使用後はグレーアウト）
    r_color = (110, 110, 110) if self.rerolled else (90, 140, 220)
    pygame.draw.rect(surface, r_color, self.reroll_rect, border_radius=12)
    rt = self.font_sub.render(
        "リロール" if not self.rerolled else "使用済", True, (255, 255, 255))
    surface.blit(rt, rt.get_rect(center=self.reroll_rect.center))

    # 決定ボタン
    pygame.draw.rect(surface, (250, 215, 40),
                     self.confirm_rect, border_radius=12)
    ct = self.font_sub.render("決定", True, (30, 30, 30))
    surface.blit(ct, ct.get_rect(center=self.confirm_rect.center))
