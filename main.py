import random
import sys
import pygame
from src.settings import (
    SCREEN_WIDTH, SCREEN_HEIGHT, FPS,
    WALL_THICKNESS, PLAYER_SIZE, DIRS, COLOR_BG, DEBUG_MODE
)
from src.world.floor_generator import FloorGenerator
from src.world.room import SecretRoom
from src.entities.player import Player
from src.entities.enemy import Enemy, load_enemies_data
from src.combat.weapon import load_weapons, SlashEffect, Projectile
from src.ui.levelup_popup import LevelUpPopup, load_skills_data
from src.ui.inventory_map import InventoryMapUI
from src.systems.encyclopedia import Encyclopedia
from src.systems.asset_manager import AssetManager
from src.ui.chest_ui import ChestUI
from src.ui.title_ui import TitleUI
from src.ui.result_ui import ResultUI
from src.systems.sound_manager import SoundManager

_SOUND = SoundManager()
_ASSETS = AssetManager()

MAX_FLOOR = 3
# フロアごとの床・壁カラー（1F / 2F / 3F）
FLOOR_THEMES = {
    1: {"floor": (212, 240, 200), "wall": (140, 140, 150)},  # 1F: 浅い草原・石壁
    2: {"floor": (195, 210, 228), "wall": (95, 110, 130)},   # 2F: 青灰色の地下石窟
    3: {"floor": (215, 185, 185), "wall": (95, 65, 75)},     # 3F: 赤黒〜暗紫の深奥
}

# 手触り設定（うっとおしかったら False にすれば即OFF）
ENABLE_HITSTOP = True
HITSTOP_DURATION = 0.04


class DamageText:
  """頭上に浮かんで消えるダメージ数値"""

  def __init__(self, x: float, y: float, text: str, color=(255, 255, 255)):
    self.pos = pygame.Vector2(x, y)
    self.text = text
    self.color = color
    self.timer = 0.55
    self.max_timer = 0.55

  def update(self, dt: float) -> bool:
    self.pos.y -= 38 * dt
    self.timer -= dt
    return self.timer > 0

  def draw(self, surface: pygame.Surface, font: pygame.font.Font):
    alpha = max(0, min(255, int(255 * (self.timer / self.max_timer))))
    surf = font.render(self.text, True, self.color)
    surf.set_alpha(alpha)
    surface.blit(surf, surf.get_rect(center=(int(self.pos.x), int(self.pos.y))))


class Particle:
  """ボス撃破時に弾ける光る粒子"""

  def __init__(self, x: float, y: float, color=(255, 230, 120)):
    self.pos = pygame.Vector2(x, y)
    angle = random.uniform(0, 6.283185)
    speed = random.uniform(90, 290)
    self.vel = pygame.Vector2(speed, 0).rotate_rad(angle)
    self.color = color
    self.size = random.randint(3, 7)
    self.timer = random.uniform(0.45, 0.85)
    self.max_timer = self.timer

  def update(self, dt: float) -> bool:
    self.pos += self.vel * dt
    self.vel *= max(0.0, 1.0 - dt * 3.2)
    self.timer -= dt
    return self.timer > 0

  def draw(self, surface: pygame.Surface):
    ratio = max(0.0, self.timer / self.max_timer)
    r = max(1, int(self.size * ratio))
    alpha = int(255 * ratio)
    s = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
    pygame.draw.circle(s, (*self.color, alpha), (r, r), r)
    surface.blit(s, (int(self.pos.x - r), int(self.pos.y - r)))


def resolve_obstacles(entity, obstacles: list[dict]):
  """プレイヤーや敵が障害物にめり込まないよう押し戻す"""
  for ob in obstacles:
    orect = ob["rect"]
    if not entity.rect.colliderect(orect):
      continue
    overlap_left = entity.rect.right - orect.left
    overlap_right = orect.right - entity.rect.left
    overlap_top = entity.rect.bottom - orect.top
    overlap_bottom = orect.bottom - entity.rect.top
    min_overlap = min(overlap_left, overlap_right, overlap_top, overlap_bottom)

    if min_overlap == overlap_left:
      entity.rect.right = orect.left
    elif min_overlap == overlap_right:
      entity.rect.left = orect.right
    elif min_overlap == overlap_top:
      entity.rect.bottom = orect.top
    else:
      entity.rect.top = orect.bottom

    entity.pos.update(entity.rect.centerx, entity.rect.centery)


def get_room_solid_obstacles(room) -> list[dict]:
  """障害物（壁・柱）に加えて、宝箱の当たり判定もまとめたリストを返す"""
  obs = list(getattr(room, "obstacles", []))
  if room.room_type == "treasure":
    chest_rect = pygame.Rect(0, 0, 48, 48)
    chest_rect.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
    obs.append({"rect": chest_rect, "type": "chest"})
  return obs


def spawn_room_enemies(room, enemies_data: list[dict], difficulty: str = "normal", current_floor: int = 1):
  """部屋タイプに応じて敵をスポーンさせる（1回だけ）"""
  if room.spawned:
    return
  room.spawned = True
  if room.room_type in ("monster", "treasure"):
    candidates = [e for e in enemies_data if e.get(
        "rank") in ("weak", "strong") and e.get("floor", 1) <= current_floor]
    if not candidates:
      candidates = [e for e in enemies_data if e.get(
          "rank") in ("weak", "strong")]
    if not candidates:
      return
    count = random.randint(
        2, 4) if room.room_type == "monster" else random.randint(1, 3)

    door_safe_zones = [
        room.get_door_rect(d).inflate(180, 180) for d in room.neighbors
    ]

    for _ in range(count):
      data = random.choice(candidates)
      size = 64 if data.get("rank") == "boss" else 38
      x, y = SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2
      for _ in range(50):
        tx = random.randint(WALL_THICKNESS + 100,
                            SCREEN_WIDTH - WALL_THICKNESS - 100)
        ty = random.randint(WALL_THICKNESS + 100,
                            SCREEN_HEIGHT - WALL_THICKNESS - 100)
        test_rect = pygame.Rect(0, 0, size, size)
        test_rect.center = (tx, ty)

        hit_obstacle = any(
            test_rect.colliderect(ob["rect"])
            for ob in getattr(room, "obstacles", [])
        )
        hit_pit = any(
            test_rect.colliderect(pit["rect"])
            for pit in getattr(room, "pits", [])
        )
        hit_door_zone = any(
            test_rect.colliderect(zone) for zone in door_safe_zones
        )

        if not hit_obstacle and not hit_pit and not hit_door_zone:
          x, y = tx, ty
          break
      room.enemies.append(Enemy(x, y, data, difficulty=difficulty))
  elif room.room_type == "boss":
    bosses = [e for e in enemies_data if e.get(
        "rank") == "boss" and e.get("floor", 1) == current_floor]
    if not bosses:
      bosses = [e for e in enemies_data if e.get("rank") == "boss"]
    if bosses:
      room.enemies.append(
          Enemy(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 80, bosses[0], difficulty=difficulty))


def apply_skill(player: Player, skill: dict):
  """選ばれたスキル（簡易効果反映）"""
  sid = skill.get("id", "")
  power = int(skill.get("power", 0))
  if sid == "hp_up":
    player.max_hp += power
    player.hp = min(player.max_hp, player.hp + power)
  elif sid == "atk_up":
    player.base_atk += power
  else:
    player.base_atk += 2
    player.hp = min(player.max_hp, player.hp + 10)


def open_or_interact_room(room, player: Player, chest_ui: ChestUI, weapon_list: list, skills_data: list[dict], encyclopedia: Encyclopedia, acquired_skills: list[str]) -> str:
  """E/Fキーで調べる（宝箱・回復の泉・階段・ボス遺物・隠し部屋）"""
  center_rect = pygame.Rect(0, 0, 120, 120)
  center_rect.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
  if not player.rect.colliderect(center_rect):
    return ""

  if room.room_type == "secret":
    if not getattr(room, "reward_claimed", False):
      room.reward_claimed = True
      kind = getattr(room, "secret_kind", "bonus_loot")
      if kind == "legend_skill":
        legend = next((s for s in skills_data if s.get("rarity") ==
                      "legend"), skills_data[0] if skills_data else None)
        if legend:
          apply_skill(player, legend)
          acquired_skills.append(legend.get("name", legend.get("id", "伝説スキル")))
          encyclopedia.unlock("skills", legend.get("id", ""))
          return f"隠し報酬：伝説スキル「{legend.get('name', 'スキル')}」を習得！"
        return "隠し報酬：力がみなぎった！（攻撃力+5）"
      elif kind == "rare_item":
        encyclopedia.unlock("items", "secret_relic")
        player.base_atk += 5
        player.max_hp += 20
        player.hp = player.max_hp
        return "隠し報酬：激レア遺物を発見！図鑑に登録された！"
      else:
        player.hp = player.max_hp
        return "隠し報酬：少しレアな秘薬でHPが全回復した！"
    else:
      return "__EXIT_SECRET__"

  if room.room_type == "boss" and getattr(room, "stairs_open", False):
    return "__NEXT_FLOOR__"

  if room.room_type == "boss" and getattr(room, "boss_drop_active", False):
    setattr(room, "boss_drop_active", False)
    return "__ENDING__"

  if room.room_type == "treasure":
    if room.enemies:
      return "敵をすべて倒さないと開かない！"
    if not hasattr(room, "chest_grid"):
      grid: list[list[dict | None]] = [
          [None for _ in range(5)] for _ in range(4)]
      for _ in range(random.randint(2, 4)):
        r, c = random.randint(0, 3), random.randint(0, 4)
        if random.random() < 0.6 and weapon_list:
          w = random.choice(weapon_list)
          grid[r][c] = {"name": w.name, "type": "weapon", "obj": w}
        else:
          grid[r][c] = {"name": "回復薬", "type": "item", "id": "potion"}
      room.chest_grid = grid
      room.opened = True
    chest_ui.open(room)
    return ""

  if room.room_type == "heal" and not getattr(room, "healed", False):
    room.healed = True
    player.hp = player.max_hp
    return "回復の泉で HP が全回復した！"
  return ""


def snapshot_encyclopedia(encyclopedia: Encyclopedia) -> dict[str, set[str]]:
  return {k: set(v) for k, v in encyclopedia.data.items()}


def diff_encyclopedia(before: dict[str, set[str]], encyclopedia: Encyclopedia) -> list[str]:
  labels = {
      "weapons": "武器",
      "armors": "防具",
      "skills": "スキル",
      "items": "アイテム",
      "monsters": "モンスター",
  }
  added = []
  for cat, items in encyclopedia.data.items():
    for item_id in sorted(items - before.get(cat, set())):
      added.append(f"[{labels.get(cat, cat)}] {item_id}")
  return added


def main():
  pygame.init()
  screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
  pygame.display.set_caption("Roguelike Prototype")
  clock = pygame.time.Clock()
  font = pygame.font.SysFont("meiryo", 22)
  font_big = pygame.font.SysFont("meiryo", 48, bold=True)
  small_font = pygame.font.SysFont("meiryo", 15)
  q_font = pygame.font.SysFont("meiryo", 16, bold=True)

  weapons = load_weapons("data/weapons.json")
  weapon_list = list(weapons.values())
  main_w = weapon_list[0]
  sub_w = weapon_list[1] if len(weapon_list) > 1 else None

  enemies_data = load_enemies_data("data/enemies.json")
  skills_data = load_skills_data("data/skills.json")

  encyclopedia = Encyclopedia()
  title_ui = TitleUI()
  result_ui = ResultUI()

  game_state = "title"
  gameover_fade = 0.0
  btn_view_result = pygame.Rect(
      SCREEN_WIDTH // 2 - 130, SCREEN_HEIGHT // 2 + 60, 260, 58)
  ending_fade = 0.0
  btn_ending_next = pygame.Rect(
      SCREEN_WIDTH // 2 - 130, SCREEN_HEIGHT // 2 + 60, 260, 58)

  player_name = "冒険者"
  current_floor = 1
  difficulty = "normal"
  acquired_skills: list[str] = []
  enc_before: dict[str, set[str]] = {}

  # 初期はアクティブスキル未所持（レベルアップ等で取得すると追加される）
  active_skills: list[dict] = []
  active_skill_idx = 0
  skill_cooldowns: dict[str, float] = {}

  generator = FloorGenerator(floor_num=1)
  rooms, current_room = generator.generate()
  player = Player(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2, main_w, sub_w)
  levelup_popup = LevelUpPopup(skills_data)
  inv_ui = InventoryMapUI()
  chest_ui = ChestUI()

  slashes: list[SlashEffect] = []
  damage_texts: list[DamageText] = []
  show_damage_numbers = True
  debug_mode = DEBUG_MODE
  hitstop_timer = 0.0
  display_hp = float(player.hp)
  last_hp = player.hp
  hp_flash_timer = 0.0

  particles: list[Particle] = []
  boss_defeat_timer = 0.0
  projectiles: list[Projectile] = []
  exp_to_next = 30
  player_hit_inv = 0.0
  toast_msg = ""
  toast_timer = 0.0
  transitioning = False
  trans_timer = 0.0
  trans_duration = 0.25
  trans_dir = "N"
  next_room = None

  def start_new_game(config: dict):
    nonlocal game_state, player_name, current_floor, difficulty, acquired_skills, enc_before
    nonlocal active_skills, active_skill_idx, skill_cooldowns
    nonlocal generator, rooms, current_room, player, levelup_popup, inv_ui, chest_ui
    nonlocal slashes, projectiles, exp_to_next, player_hit_inv, toast_msg, toast_timer
    nonlocal transitioning, trans_timer, next_room, gameover_fade, ending_fade
    nonlocal display_hp, last_hp, hp_flash_timer, particles, boss_defeat_timer

    player_name = config.get("name", "冒険者")
    difficulty = config.get("difficulty", "normal")
    current_floor = 1
    acquired_skills = []
    active_skills = []
    active_skill_idx = 0
    skill_cooldowns = {}
    enc_before = snapshot_encyclopedia(encyclopedia)
    gameover_fade = 0.0
    ending_fade = 0.0

    generator = FloorGenerator(floor_num=current_floor)
    rooms, current_room = generator.generate()
    player = Player(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2, main_w, sub_w)

    if main_w:
      encyclopedia.unlock("weapons", main_w.id)
    if sub_w:
      encyclopedia.unlock("weapons", sub_w.id)

    levelup_popup = LevelUpPopup(skills_data)
    inv_ui = InventoryMapUI()
    chest_ui = ChestUI()

    slashes = []
    projectiles = []
    exp_to_next = 30
    player_hit_inv = 0.0
    toast_msg = ""
    toast_timer = 0.0
    transitioning = False
    trans_timer = 0.0
    next_room = None
    game_state = "playing"
    _SOUND.play_bgm(f"floor_{current_floor}f")

    display_hp = float(player.hp)
    last_hp = player.hp
    hp_flash_timer = 0.0
    particles = []
    boss_defeat_timer = 0.0

  def go_next_floor():
    nonlocal current_floor, generator, rooms, current_room, slashes, projectiles, toast_msg, toast_timer
    if current_floor >= MAX_FLOOR:
      finish_game(is_clear=True)
      return
    current_floor += 1
    _SOUND.play_bgm(f"floor_{current_floor}f")
    generator = FloorGenerator(floor_num=current_floor)
    rooms, current_room = generator.generate()
    player.pos.update(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
    player.rect.center = (int(player.pos.x), int(player.pos.y))
    player.entry_pos = player.pos.copy()
    slashes.clear()
    projectiles.clear()
    toast_msg = f"第{current_floor}層に到達した！"
    toast_timer = 2.5

  def finish_game(is_clear: bool):
    nonlocal game_state
    if is_clear:
      encyclopedia.unlock("items", "boss_crown")
    new_recs = diff_encyclopedia(enc_before, encyclopedia)
    result_ui.open(
        player_name=player_name,
        is_clear=is_clear,
        reached_floor=current_floor,
        level=player.level,
        acquired_skills=acquired_skills,
        new_records=new_recs,
    )
    game_state = "result"

  while True:
    dt = clock.tick(FPS) / 1000.0

    # --- タイトル画面 ---
    if game_state == "title":
      for event in pygame.event.get():
        if event.type == pygame.QUIT:
          pygame.quit()
          sys.exit()
        start_cfg = title_ui.handle_event(event)
        if start_cfg is not None:
          start_new_game(start_cfg)
      title_ui.draw(screen, encyclopedia)
      pygame.display.flip()
      continue

    # --- リザルト画面 ---
    if game_state == "result":
      for event in pygame.event.get():
        if event.type == pygame.QUIT:
          pygame.quit()
          sys.exit()
        if result_ui.handle_event(event):
          title_ui.mode = "main"
          game_state = "title"
      result_ui.draw(screen)
      pygame.display.flip()
      continue

    # --- エンディング画面 ---
    if game_state == "ending":
      ending_fade = min(255.0, ending_fade + dt * 200.0)
      for event in pygame.event.get():
        if event.type == pygame.QUIT:
          pygame.quit()
          sys.exit()
        if ending_fade >= 180:
          if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
            finish_game(is_clear=True)
          elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if btn_ending_next.collidepoint(event.pos):
              finish_game(is_clear=True)

      screen.fill((20, 24, 38))
      fade_surf = pygame.Surface(
          (SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
      fade_surf.fill((255, 245, 210, int(ending_fade * 0.2)))
      screen.blit(fade_surf, (0, 0))

      if ending_fade >= 100:
        clr_txt = font_big.render(
            "DUNGEON CLEARED", True, (255, 220, 90))
        screen.blit(clr_txt, clr_txt.get_rect(
            center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 50)))
        sub_txt = font.render(
            f"{player_name}は深奥の主を討ち果たした", True, (240, 240, 240))
        screen.blit(sub_txt, sub_txt.get_rect(
            center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 5)))

      if ending_fade >= 180:
        pygame.draw.rect(screen, (255, 255, 255),
                         btn_ending_next, border_radius=10)
        pygame.draw.rect(screen, (180, 160, 100),
                         btn_ending_next, 2, border_radius=10)
        bt = font.render("冒険譚を見る", True, (20, 20, 20))
        screen.blit(bt, bt.get_rect(center=btn_ending_next.center))

      pygame.display.flip()
      continue

    # --- ゲームオーバー演出 ---
    if game_state == "gameover_wait":
      gameover_fade = min(255.0, gameover_fade + dt * 260.0)
      for event in pygame.event.get():
        if event.type == pygame.QUIT:
          pygame.quit()
          sys.exit()
        if gameover_fade >= 180:
          if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
            finish_game(is_clear=False)
          elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if btn_view_result.collidepoint(event.pos):
              finish_game(is_clear=False)

      screen.fill(COLOR_BG)
      current_room.draw(screen, floor_num=current_floor)
      for e in current_room.enemies:
        e.draw(screen)
      player.draw(screen)

      fade_surf = pygame.Surface(
          (SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
      fade_surf.fill((0, 0, 0, int(gameover_fade)))
      screen.blit(fade_surf, (0, 0))

      if gameover_fade >= 140:
        dead_txt = font_big.render("力尽きた...", True, (235, 80, 80))
        screen.blit(dead_txt, dead_txt.get_rect(
            center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 - 40)))

      if gameover_fade >= 200:
        pygame.draw.rect(screen, (255, 255, 255),
                         btn_view_result, border_radius=10)
        pygame.draw.rect(screen, (180, 180, 180),
                         btn_view_result, 2, border_radius=10)
        bt = font.render("結果を見る", True, (20, 20, 20))
        screen.blit(bt, bt.get_rect(center=btn_view_result.center))

      pygame.display.flip()
      continue

    # --- ゲーム本編 ---
    if player_hit_inv > 0:
      player_hit_inv -= dt
    if player.hp < last_hp:
      hp_flash_timer = 0.14
    last_hp = player.hp
    if hp_flash_timer > 0:
      hp_flash_timer = max(0.0, hp_flash_timer - dt)

    if display_hp > player.hp:
      display_hp = max(float(player.hp), display_hp -
                       max(35.0, (display_hp - player.hp) * 4.5) * dt)
    else:
      display_hp = float(player.hp)

    if boss_defeat_timer > 0:
      boss_defeat_timer = max(0.0, boss_defeat_timer - dt)
      dt_sim = dt * 0.25
    elif hitstop_timer > 0:
      hitstop_timer -= dt
      dt_sim = 0.0
    else:
      dt_sim = dt

    if toast_timer > 0:
      toast_timer -= dt
    for sid in list(skill_cooldowns.keys()):
      if skill_cooldowns[sid] > 0:
        skill_cooldowns[sid] = max(0.0, skill_cooldowns[sid] - dt_sim)
    if getattr(current_room, "secret_hint_timer", 0.0) > 0:
      current_room.secret_hint_timer = max(
          0.0, current_room.secret_hint_timer - dt)

    for event in pygame.event.get():
      if event.type == pygame.QUIT:
        pygame.quit()
        sys.exit()

      if levelup_popup.active:
        chosen = levelup_popup.handle_event(event)
        if chosen:
          apply_skill(player, chosen)
          acquired_skills.append(chosen.get(
              "name", chosen.get("id", "スキル")))
          encyclopedia.unlock("skills", chosen.get("id", ""))
          if chosen.get("category") == "active":
            if not any(s.get("id") == chosen.get("id") for s in active_skills):
              active_skills.append(chosen)
              toast_msg = f"スキル習得：{chosen.get('name', '')}（Tabで切替）"
              toast_timer = 2.0
        continue

      if chest_ui.active:
        chest_ui.handle_event(event, player, inv_ui, encyclopedia)
        continue

      if event.type == pygame.KEYDOWN and event.key in (pygame.K_i, pygame.K_ESCAPE):
        inv_ui.toggle(player)
        continue

      if inv_ui.active:
        inv_ui.handle_event(event, player)
        continue

      if event.type == pygame.KEYDOWN and not transitioning:
        if event.key == pygame.K_r:
          rooms, current_room = generator.generate()
          player.pos.update(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
          player.rect.center = (int(player.pos.x), int(player.pos.y))
          player.entry_pos = player.pos.copy()
          slashes.clear()
          projectiles.clear()
        elif event.key == pygame.K_q:
          player.switch_weapon()
        elif event.key == pygame.K_TAB and active_skills:
          active_skill_idx = (active_skill_idx + 1) % len(active_skills)
          cur_sk = active_skills[active_skill_idx]
          toast_msg = f"スキル切替：{cur_sk.get('name', '')}"
          toast_timer = 1.0
        elif event.key == pygame.K_m and active_skills:
          cur_sk = active_skills[active_skill_idx]
          sid = cur_sk.get("id", "")
          if skill_cooldowns.get(sid, 0.0) <= 0:
            cd_val = float(cur_sk.get("cooldown", 3.0))
            dmg = int(cur_sk.get("power", 20))
            eff = cur_sk.get("effect_id", "")
            skill_cooldowns[sid] = cd_val

            if eff == "shoot_fireball":
              projectiles.append(Projectile(
                  player.pos, player.facing, dmg, 420))
            elif eff == "aoe_meteor":
              for e in current_room.enemies:
                if e.is_alive and e.pos.distance_to(player.pos) <= 280:
                  e.take_damage(dmg)
                  if show_damage_numbers:
                    damage_texts.append(
                        DamageText(e.pos.x, e.rect.top - 6,
                                   f"{dmg}!", (200, 90, 255))
                    )
            else:
              # aoe_spin など周囲攻撃のデフォルト
              for e in current_room.enemies:
                if e.is_alive and e.pos.distance_to(player.pos) <= 170:
                  e.take_damage(dmg)
                  if show_damage_numbers:
                    damage_texts.append(
                        DamageText(e.pos.x, e.rect.top - 6,
                                   f"{dmg}!", (90, 200, 255))
                    )
            toast_msg = f"{cur_sk.get('name', 'スキル')} 発動！"
            toast_timer = 1.2
          else:
            toast_msg = f"準備中...（あと {skill_cooldowns[sid]:.1f}秒）"
            toast_timer = 0.8
        elif event.key in (pygame.K_c, pygame.K_1):
          toast_msg = inv_ui.use_potion_shortcut(player)
          toast_timer = 1.6
        elif event.key == pygame.K_n:
          show_damage_numbers = not show_damage_numbers
          toast_msg = f"ダメージ数値：{'ON' if show_damage_numbers else 'OFF'}"
          toast_timer = 1.5
        elif event.key == pygame.K_F3:
          debug_mode = not debug_mode
          toast_msg = f"デバッグモード：{'ON' if debug_mode else 'OFF'}"
          toast_timer = 1.5
        elif event.key in (pygame.K_e, pygame.K_f):
          res = open_or_interact_room(
              current_room, player, chest_ui, weapon_list,
              skills_data, encyclopedia, acquired_skills
          )
          if res == "__NEXT_FLOOR__":
            go_next_floor()
          elif res == "__EXIT_SECRET__" and isinstance(current_room, SecretRoom):
            current_room = current_room.return_room
            player.pos = player.entry_pos.copy()
            player.rect.center = (int(player.pos.x), int(player.pos.y))
            toast_msg = "元の部屋に戻った！"
            toast_timer = 1.8
          elif res == "__ENDING__":
            encyclopedia.unlock("items", "boss_crown")
            ending_fade = 0.0
            game_state = "ending"
          elif res:
            toast_msg = res
            toast_timer = 2.0
        elif event.key in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_k):
          player.start_dodge()
          _SOUND.play_se("dodge")
        elif event.key in (pygame.K_j, pygame.K_z, pygame.K_SPACE):
          player.try_attack(slashes, projectiles)
          _SOUND.play_se("attack")

    if levelup_popup.active:
      screen.fill(COLOR_BG)
      current_room.draw(screen, floor_num=current_floor)
      for e in current_room.enemies:
        e.draw(screen)
      player.draw(screen)
      levelup_popup.draw(screen)
      pygame.display.flip()
      continue

    if inv_ui.active:
      screen.fill(COLOR_BG)
      current_room.draw(screen, floor_num=current_floor)
      for e in current_room.enemies:
        e.draw(screen)
      player.draw(screen)
      inv_ui.draw(screen, player, list(rooms.values()),
                  current_room, current_floor=current_floor)
      pygame.display.flip()
      continue

    if chest_ui.active:
      screen.fill(COLOR_BG)
      current_room.draw(screen, floor_num=current_floor)
      for e in current_room.enemies:
        e.draw(screen)
      player.draw(screen)
      chest_ui.draw(screen, player, inv_ui)
      pygame.display.flip()
      continue

    if transitioning and next_room is not None:
      trans_timer += dt
      t = min(1.0, trans_timer / trans_duration)
      dx, dy = DIRS[trans_dir]

      screen.fill(COLOR_BG)
      current_room.draw(screen, -dx * SCREEN_WIDTH *
                        t, -dy * SCREEN_HEIGHT * t, floor_num=current_floor)
      next_room.draw(screen, dx * SCREEN_WIDTH * (1 - t),
                     dy * SCREEN_HEIGHT * (1 - t), floor_num=current_floor)

      if t >= 1.0:
        current_room = next_room
        current_room.visited = True
        spawn_room_enemies(current_room, enemies_data,
                           difficulty=difficulty, current_floor=current_floor)

        pits = getattr(current_room, "pits", [])
        if pits and not getattr(current_room, "secret_hint_played", False):
          if any(p.get("is_secret") for p in pits):
            current_room.secret_hint_timer = 1.0
            current_room.secret_hint_played = True

        next_room = None
        transitioning = False
        slashes.clear()
        projectiles.clear()
        margin = WALL_THICKNESS + PLAYER_SIZE // 2 + 12
        if trans_dir == "N":
          player.pos.update(SCREEN_WIDTH // 2, SCREEN_HEIGHT - margin)
        elif trans_dir == "S":
          player.pos.update(SCREEN_WIDTH // 2, margin)
        elif trans_dir == "W":
          player.pos.update(SCREEN_WIDTH - margin, SCREEN_HEIGHT // 2)
        elif trans_dir == "E":
          player.pos.update(margin, SCREEN_HEIGHT // 2)
        player.rect.center = (int(player.pos.x), int(player.pos.y))
        player.entry_pos = player.pos.copy()
        player.pit_fall_timer = 0.0
    else:
      player.update(dt_sim)

      keys = pygame.key.get_pressed()
      moving = any(keys[k] for k in (
          pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d,
          pygame.K_UP, pygame.K_LEFT, pygame.K_DOWN, pygame.K_RIGHT
      ))

      hit_pit = None
      for pit in getattr(current_room, "pits", []):
        if player.rect.colliderect(pit["rect"]):
          hit_pit = pit
          orect = pit["rect"]
          overlap_left = player.rect.right - orect.left
          overlap_right = orect.right - player.rect.left
          overlap_top = player.rect.bottom - orect.top
          overlap_bottom = orect.bottom - player.rect.top
          min_overlap = min(overlap_left, overlap_right,
                            overlap_top, overlap_bottom)
          if min_overlap == overlap_left:
            player.rect.right = orect.left
          elif min_overlap == overlap_right:
            player.rect.left = orect.right
          elif min_overlap == overlap_top:
            player.rect.bottom = orect.top
          else:
            player.rect.top = orect.bottom
          player.pos.update(player.rect.centerx, player.rect.centery)
          break

      if hit_pit is not None and moving:
        player.pit_fall_timer = getattr(player, "pit_fall_timer", 0.0) + dt
        if player.pit_fall_timer >= 0.35:
          player.pit_fall_timer = 0.0
          if hit_pit.get("is_secret") and not hit_pit.get("used"):
            hit_pit["used"] = True
            secret_room = SecretRoom(current_room, hit_pit["secret_kind"])
            current_room = secret_room
            player.pos.update(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 120)
            player.rect.center = (int(player.pos.x), int(player.pos.y))
            slashes.clear()
            projectiles.clear()
            toast_msg = "隠し部屋を発見した！（中央で E キー）"
            toast_timer = 3.0
            continue
          else:
            dmg = max(1, int(player.max_hp * 0.10))
            player.hp = max(0, player.hp - dmg)
            player.pos = player.entry_pos.copy()
            player.rect.center = (int(player.pos.x), int(player.pos.y))
            player_hit_inv = 0.8
            toast_msg = f"奈落に落ちた！ -{dmg} ダメージ"
            toast_timer = 2.0
      else:
        player.pit_fall_timer = 0.0

      # 斬撃ヒット＆ノックバック
      new_slashes = []
      for s in slashes:
        hit_enemies = getattr(s, "hit_enemies", None)
        if hit_enemies is None:
          hit_enemies = set()
          setattr(s, "hit_enemies", hit_enemies)
        for e in current_room.enemies:
          if e.is_alive and id(e) not in hit_enemies and s.rect.colliderect(e.rect):
            hit_enemies.add(id(e))
            e.take_damage(s.damage)
            _SOUND.play_se("hit")
            is_fin = getattr(s, "is_finisher", False)
            if show_damage_numbers:
              t_col = (255, 195, 45) if is_fin else (255, 235, 120)
              t_str = f"{s.damage}!" if is_fin else f"{s.damage}"
              damage_texts.append(
                  DamageText(e.pos.x, e.rect.top - 6, t_str, t_col)
              )
            if ENABLE_HITSTOP:
              hitstop_timer = HITSTOP_DURATION
            if hasattr(e, "apply_knockback"):
              e.apply_knockback(e.pos - player.pos, force=280.0)
        if s.update(dt_sim):
          new_slashes.append(s)
      slashes = new_slashes

      # 弾ヒット＆ノックバック
      new_proj = []
      for p in projectiles:
        hit = False
        for ob in current_room.obstacles:
          if p.rect.colliderect(ob["rect"]):
            hit = True
            break
        if not hit:
          for e in current_room.enemies:
            if e.is_alive and p.rect.colliderect(e.rect):
              e.take_damage(p.damage)
              _SOUND.play_se("hit")
              if ENABLE_HITSTOP:
                hitstop_timer = HITSTOP_DURATION
              if hasattr(e, "apply_knockback"):
                e.apply_knockback(e.pos - player.pos, force=220.0)
              hit = True
              break
        if not hit and p.update(dt_sim):
          new_proj.append(p)
      projectiles = new_proj

      solid_obs = get_room_solid_obstacles(current_room)

      # 敵の更新・奈落即死・経験値処理
      alive_enemies = []
      for e in current_room.enemies:
        if e.is_alive:
          e.update(dt_sim, player.pos, getattr(current_room, "pits", []))
          resolve_obstacles(e, solid_obs)

          e_on_pit = any(e.rect.colliderect(pit["rect"])
                         for pit in getattr(current_room, "pits", []))
          if e_on_pit:
            if getattr(e, "knockback_vel", pygame.Vector2(0, 0)).length_squared() > 20.0:
              e.hp = 0
              toast_msg = f"{e.name} を奈落に突き落とした！"
              toast_timer = 1.8
            else:
              e.pit_fall_timer = getattr(e, "pit_fall_timer", 0.0) + dt
              if e.pit_fall_timer >= 0.45:
                e.hp = 0
                toast_msg = f"{e.name} は奈落に落ちた！"
                toast_timer = 1.8
          else:
            e.pit_fall_timer = 0.0

          if e.is_alive:
            atk_rect = getattr(e, "attack_rect", None)
            if (
                atk_rect is not None
                and not getattr(e, "attack_has_hit", False)
                and atk_rect.colliderect(player.rect)
                and player.dodge_active_timer <= 0
            ):
              e.attack_has_hit = True
              if player_hit_inv <= 0:
                dmg = e.atk // 2 if player.is_guarding else e.atk
                player.hp = max(0, player.hp - max(1, dmg))
                _SOUND.play_se("damage")
                player_hit_inv = 0.6

            if e.rect.colliderect(player.rect) and player.dodge_active_timer <= 0:
              diff = player.pos - e.pos
              if diff.length_squared() == 0:
                diff = pygame.Vector2(1, 0)
              push = diff.normalize() * 3.0
              player.pos += push
              e.pos -= push * 0.5
              player.rect.center = (int(player.pos.x), int(player.pos.y))
              e.rect.center = (int(e.pos.x), int(e.pos.y))

            alive_enemies.append(e)
            continue

        if not e.is_alive:
          edata = getattr(e, "data", {})
          encyclopedia.unlock("monsters", edata.get(
              "id", getattr(e, "name", "")))
          player.exp += e.exp
          if getattr(e, "rank", "") == "boss":
            boss_defeat_timer = 0.65
            hitstop_timer = 0.12
            for _ in range(32):
              col = random.choice(
                  [(255, 230, 100), (255, 160, 80), (255, 255, 255)])
              particles.append(Particle(e.pos.x, e.pos.y, col))
          if player.exp >= exp_to_next:
            player.exp -= exp_to_next
            player.level += 1
            exp_to_next = int(exp_to_next * 1.3)
            levelup_popup.open()

      # 敵同士が重ならないよう押し離す
      for i in range(len(alive_enemies)):
        for j in range(i + 1, len(alive_enemies)):
          e1, e2 = alive_enemies[i], alive_enemies[j]
          if e1.rect.colliderect(e2.rect):
            diff = e1.pos - e2.pos
            if diff.length_squared() == 0:
              diff = pygame.Vector2(1, 0)
            push = diff.normalize() * 2.0
            e1.pos += push
            e2.pos -= push
            e1.rect.center = (int(e1.pos.x), int(e1.pos.y))
            e2.rect.center = (int(e2.pos.x), int(e2.pos.y))

      current_room.enemies = alive_enemies
      particles = [pt for pt in particles if pt.update(dt)]
      damage_texts = [t for t in damage_texts if t.update(dt)]

      if current_room.room_type == "boss" and not current_room.enemies:
        if current_floor < MAX_FLOOR:
          if not getattr(current_room, "stairs_open", False):
            setattr(current_room, "stairs_open", True)
            toast_msg = "階段が現れた！（中央で E キー）"
            toast_timer = 3.0
        else:
          if not getattr(current_room, "boss_drop_active", False):
            setattr(current_room, "boss_drop_active", True)
            toast_msg = "深奥ボスの遺物が残った！（中央で E キー）"
            toast_timer = 3.5

      if player.hp <= 0:
        gameover_fade = 0.0
        game_state = "gameover_wait"
        continue

      hit_door = None
      if not current_room.enemies:
        for direction in current_room.neighbors:
          if player.rect.colliderect(current_room.get_door_rect(direction)):
            hit_door = direction
            break

      if hit_door:
        transitioning = True
        trans_timer = 0.0
        trans_dir = hit_door
        next_room = current_room.neighbors[hit_door]
      else:
        player.clamp_to_room()
        resolve_obstacles(player, solid_obs)

      # --- 部屋・フロア描画 ---
      theme = FLOOR_THEMES.get(current_floor, FLOOR_THEMES[1])
      screen.fill(theme["wall"])
      current_room.draw(screen, floor_num=current_floor)

      if debug_mode:
        tint = pygame.Surface((SCREEN_WIDTH, SCREEN_HEIGHT), pygame.SRCALPHA)
        if current_floor == 1:
          tint.fill((40, 160, 80, 60))
        elif current_floor == 2:
          tint.fill((40, 90, 180, 95))
        elif current_floor == 3:
          tint.fill((160, 30, 40, 105))
        screen.blit(tint, (0, 0))

      # --- 宝箱・回復の泉・階段・遺物・隠し部屋報酬の描画 ---
      obj_rect = pygame.Rect(0, 0, 48, 48)
      obj_rect.center = (SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2)
      if current_room.room_type == "secret":
        if not getattr(current_room, "reward_claimed", False):
          pygame.draw.circle(screen, (255, 220, 100), obj_rect.center, 26)
          pygame.draw.circle(screen, (255, 255, 255), obj_rect.center, 26, 3)
          sr_lbl = small_font.render("報酬", True, (60, 40, 10))
          screen.blit(sr_lbl, sr_lbl.get_rect(center=obj_rect.center))
        else:
          pygame.draw.rect(screen, (140, 80, 220), obj_rect, border_radius=8)
          pygame.draw.rect(screen, (255, 255, 255),
                           obj_rect, 3, border_radius=8)
          ex_lbl = small_font.render("戻る", True, (255, 255, 255))
          screen.blit(ex_lbl, ex_lbl.get_rect(center=obj_rect.center))
      elif current_room.room_type == "treasure":
        locked = len(current_room.enemies) > 0
        opened = getattr(current_room, "opened", False)
        chest_tex = "tiles/chest_open.png" if opened else "tiles/chest_closed.png"
        chest_img = _ASSETS.get_image(chest_tex, obj_rect.w, obj_rect.h)
        if chest_img is not None:
          screen.blit(chest_img, obj_rect.topleft)
        else:
          if locked:
            col = (120, 100, 80)
          elif opened:
            col = (140, 110, 60)
          else:
            col = (235, 190, 50)
          pygame.draw.rect(screen, col, obj_rect, border_radius=6)
          pygame.draw.rect(screen, (60, 40, 10),
                           obj_rect, 3, border_radius=6)
      elif current_room.room_type == "heal":
        heal_img = _ASSETS.get_image("tiles/heal.png", obj_rect.w, obj_rect.h)
        if heal_img is not None:
          screen.blit(heal_img, obj_rect.topleft)
        else:
          col = (120, 160, 180) if getattr(
              current_room, "healed", False) else (80, 210, 255)
          pygame.draw.circle(screen, col, obj_rect.center, 26)
          pygame.draw.circle(screen, (255, 255, 255),
                             obj_rect.center, 26, 3)
      elif current_room.room_type == "boss" and getattr(current_room, "stairs_open", False):
        stairs_img = _ASSETS.get_image(
            "tiles/stairs.png", obj_rect.w, obj_rect.h)
        if stairs_img is not None:
          screen.blit(stairs_img, obj_rect.topleft)
        else:
          pygame.draw.rect(screen, (140, 80, 220),
                           obj_rect, border_radius=8)
          pygame.draw.rect(screen, (255, 255, 255),
                           obj_rect, 3, border_radius=8)
          st_lbl = small_font.render("階段", True, (255, 255, 255))
          screen.blit(st_lbl, st_lbl.get_rect(center=obj_rect.center))
      elif current_room.room_type == "boss" and getattr(current_room, "boss_drop_active", False):
        crown_img = _ASSETS.get_image(
            "items/boss_crown.png", obj_rect.w, obj_rect.h)
        if crown_img is not None:
          screen.blit(crown_img, obj_rect.topleft)
        else:
          pygame.draw.circle(screen, (255, 215, 60), obj_rect.center, 24)
          pygame.draw.circle(screen, (255, 255, 255),
                             obj_rect.center, 24, 3)
          dr_lbl = small_font.render("遺物", True, (60, 40, 10))
          screen.blit(dr_lbl, dr_lbl.get_rect(center=obj_rect.center))

      for e in current_room.enemies:
        e.draw(screen)
      for s in slashes:
        s.draw(screen)
      for p in projectiles:
        p.draw(screen)
      player.draw(screen)

      for pt in particles:
        pt.draw(screen)

      if show_damage_numbers:
        for t in damage_texts:
          t.draw(screen, font)

    # --- HUD表示 ---
    pygame.draw.circle(screen, (220, 235, 245), (42, 42), 30)
    pygame.draw.circle(screen, (40, 50, 60), (42, 42), 30, 3)
    lv_txt = font.render(f"{player.level}", True, (20, 20, 20))
    screen.blit(lv_txt, lv_txt.get_rect(center=(42, 42)))

    hp_ratio = max(0.0, player.hp / player.max_hp) if player.max_hp > 0 else 0.0
    delay_ratio = max(
        0.0, display_hp / player.max_hp) if player.max_hp > 0 else 0.0
    hp_bg = pygame.Rect(82, 22, 220, 24)
    pygame.draw.rect(screen, (70, 70, 70), hp_bg, border_radius=6)

    if delay_ratio > hp_ratio:
      pygame.draw.rect(screen, (255, 165, 120), (hp_bg.x, hp_bg.y, int(
          hp_bg.w * delay_ratio), hp_bg.h), border_radius=6)

    bar_col = (255, 255, 255) if hp_flash_timer > 0 else (240, 85, 85)
    pygame.draw.rect(screen, bar_col, (hp_bg.x, hp_bg.y, int(
        hp_bg.w * hp_ratio), hp_bg.h), border_radius=6)

    pygame.draw.rect(screen, (30, 30, 30), hp_bg, 2, border_radius=6)
    txt_col = (40, 40, 40) if hp_flash_timer > 0 else (255, 255, 255)
    hp_txt = font.render(
        f"{player.hp}/{player.max_hp}", True, txt_col)
    screen.blit(hp_txt, hp_txt.get_rect(center=hp_bg.center))

    exp_ratio = max(0.0, player.exp /
                    exp_to_next) if exp_to_next > 0 else 0.0
    exp_bg = pygame.Rect(82, 50, 170, 10)
    pygame.draw.rect(screen, (70, 70, 70), exp_bg, border_radius=4)
    pygame.draw.rect(screen, (250, 215, 50), (exp_bg.x, exp_bg.y, int(
        exp_bg.w * exp_ratio), exp_bg.h), border_radius=4)

    sub_slot = 1 - player.active_slot
    sub_w_cur = player.weapon_slots[sub_slot]
    main_w_cur = player.current_weapon

    sub_center = (SCREEN_WIDTH - 42, 34)
    pygame.draw.circle(screen, (210, 220, 230), sub_center, 26)
    pygame.draw.circle(screen, (100, 120, 150), sub_center, 26, 2)
    if sub_w_cur:
      sw_tex = getattr(sub_w_cur, "texture_path",
                       "") or f"weapons/{sub_w_cur.id}.png"
      sw_img = _ASSETS.get_image(sw_tex, 32, 32)
      if sw_img is not None:
        screen.blit(sw_img, sw_img.get_rect(center=sub_center))
      else:
        sn = small_font.render(sub_w_cur.name[:2], True, (60, 70, 90))
        screen.blit(sn, sn.get_rect(center=sub_center))

    main_center = (SCREEN_WIDTH - 92, 48)
    pygame.draw.circle(screen, (240, 248, 255), main_center, 32)
    pygame.draw.circle(screen, (70, 150, 230), main_center, 32, 3)
    if main_w_cur:
      mw_tex = getattr(main_w_cur, "texture_path",
                       "") or f"weapons/{main_w_cur.id}.png"
      mw_img = _ASSETS.get_image(mw_tex, 42, 42)
      if mw_img is not None:
        screen.blit(mw_img, mw_img.get_rect(center=main_center))
      else:
        wn = font.render(main_w_cur.name[:2], True, (20, 40, 90))
        screen.blit(wn, wn.get_rect(center=main_center))

    q_rect = pygame.Rect(SCREEN_WIDTH - 48, 55, 28, 24)
    pygame.draw.rect(screen, (25, 45, 70), q_rect, border_radius=4)
    q_txt = q_font.render("Q", True, (255, 255, 255))
    screen.blit(q_txt, q_txt.get_rect(center=q_rect.center))

    skill_center = (SCREEN_WIDTH - 68, 128)
    skill_r = 30
    pygame.draw.circle(screen, (255, 255, 255), skill_center, skill_r)
    pygame.draw.circle(screen, (130, 50, 120), skill_center, skill_r, 3)

    if active_skills:
      cur_sk = active_skills[active_skill_idx]
      sid = cur_sk["id"]
      cd = skill_cooldowns.get(sid, 0.0)

      sk_img = _ASSETS.get_image(f"items/skill_{sid}.png", 40, 40)
      if sk_img is not None:
        screen.blit(sk_img, sk_img.get_rect(center=skill_center))
      else:
        sk_col = (255, 110, 50) if cur_sk.get("effect_id") == "shoot_fireball" else (
            (190, 80, 255) if cur_sk.get(
                "effect_id") == "aoe_meteor" else (90, 200, 255)
        )
        st_txt = font.render(cur_sk.get("name", "")[:2], True, sk_col)
        screen.blit(st_txt, st_txt.get_rect(center=skill_center))

      if cd > 0:
        cd_surf = pygame.Surface((skill_r * 2, skill_r * 2), pygame.SRCALPHA)
        pygame.draw.circle(cd_surf, (0, 0, 0, 150), (skill_r, skill_r), skill_r)
        screen.blit(
            cd_surf, (skill_center[0] - skill_r, skill_center[1] - skill_r))
        cd_txt = small_font.render(f"{cd:.1f}", True, (255, 255, 255))
        screen.blit(cd_txt, cd_txt.get_rect(center=skill_center))
    else:
      empty_txt = font.render("-", True, (180, 180, 180))
      screen.blit(empty_txt, empty_txt.get_rect(center=skill_center))

    m_rect = pygame.Rect(skill_center[0] + 18, skill_center[1] + 8, 28, 24)
    pygame.draw.rect(screen, (25, 45, 70), m_rect, border_radius=4)
    m_txt = q_font.render("M", True, (255, 255, 255))
    screen.blit(m_txt, m_txt.get_rect(center=m_rect.center))

    if toast_timer > 0 and toast_msg:
      msg_surf = font.render(toast_msg, True, (255, 255, 255))
      msg_bg = msg_surf.get_rect(
          center=(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 55)).inflate(28, 14)
      pygame.draw.rect(screen, (25, 35, 45), msg_bg, border_radius=8)
      pygame.draw.rect(screen, (220, 220, 220),
                       msg_bg, 2, border_radius=8)
      screen.blit(msg_surf, msg_surf.get_rect(center=msg_bg.center))

    # --- ポーションHUD（HPバーの右隣） ---
    pot_count = inv_ui.count_potions()
    pot_box = pygame.Rect(hp_bg.right + 18, hp_bg.y - 4, 42, 42)
    pygame.draw.rect(screen, (240, 248, 255), pot_box, border_radius=8)
    pygame.draw.rect(screen, (40, 50, 60), pot_box, 2, border_radius=8)

    pot_img = _ASSETS.get_image("items/potion.png", 28, 28)
    if pot_img is not None:
      screen.blit(pot_img, pot_img.get_rect(center=pot_box.center))
    else:
      pot_col = (235, 70, 90) if pot_count > 0 else (150, 150, 150)
      pygame.draw.circle(
          screen, pot_col, (pot_box.centerx, pot_box.centery + 4), 10)
      pygame.draw.rect(screen, (220, 230, 240),
                       (pot_box.centerx - 4, pot_box.centery - 9, 8, 6))
      pygame.draw.rect(screen, (140, 95, 50),
                       (pot_box.centerx - 5, pot_box.centery - 12, 10, 4))

    c_rect = pygame.Rect(pot_box.right - 14, pot_box.bottom - 14, 18, 18)
    pygame.draw.rect(screen, (25, 45, 70), c_rect, border_radius=4)
    c_txt = small_font.render("C", True, (255, 255, 255))
    screen.blit(c_txt, c_txt.get_rect(center=c_rect.center))

    cnt_bg = pygame.Rect(pot_box.right - 14, pot_box.top - 6, 18, 18)
    pygame.draw.rect(screen, (255, 255, 255), cnt_bg, border_radius=9)
    pygame.draw.rect(screen, (40, 50, 60), cnt_bg, 1, border_radius=9)
    cnt_txt = small_font.render(str(pot_count), True, (20, 20, 20))
    screen.blit(cnt_txt, cnt_txt.get_rect(center=cnt_bg.center))

    pygame.display.flip()


if __name__ == "__main__":
  try:
    main()
  except BaseException as e:
    import traceback
    traceback.print_exc()
    input("Enterキーで終了...")
