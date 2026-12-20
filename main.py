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
from src.entities.enemy import load_enemies_data
from src.combat.weapon import load_weapons, SlashEffect, Projectile
from src.ui.levelup_popup import LevelUpPopup, load_skills_data
from src.ui.inventory_map import InventoryMapUI
from src.systems.encyclopedia import Encyclopedia
from src.systems.asset_manager import AssetManager
from src.ui.chest_ui import ChestUI
from src.ui.title_ui import TitleUI
from src.ui.result_ui import ResultUI
from src.systems.sound_manager import SoundManager
from src.ui.effects import DamageText, Particle
from src.ui.hud import draw_hud
from src.systems.encyclopedia_diff import diff_encyclopedia, snapshot_encyclopedia
from src.systems.room_combat import (
    apply_skill,
    get_room_solid_obstacles,
    open_or_interact_room,
    resolve_obstacles,
    spawn_room_enemies,
)
from src.ui.room_overlay import (
    draw_ending_screen,
    draw_gameover_wait_screen,
    draw_room_center_object,
)
from src.systems.combat_step import (
    activate_active_skill,
    handle_player_pit_collision,
    update_enemies_and_drops,
    update_projectiles,
    update_slashes,
)

_SOUND = SoundManager()
_ASSETS = AssetManager()

MAX_FLOOR = 3
FLOOR_THEMES = {
    1: {"floor": (212, 240, 200), "wall": (140, 140, 150)},
    2: {"floor": (195, 210, 228), "wall": (95, 110, 130)},
    3: {"floor": (215, 185, 185), "wall": (95, 65, 75)},
}

ENABLE_HITSTOP = True
HITSTOP_DURATION = 0.04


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

      draw_ending_screen(
          screen=screen,
          player_name=player_name,
          ending_fade=ending_fade,
          btn_ending_next=btn_ending_next,
          font=font,
          font_big=font_big,
      )
      pygame.display.flip()
      continue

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

      draw_gameover_wait_screen(
          screen=screen,
          current_room=current_room,
          player=player,
          current_floor=current_floor,
          gameover_fade=gameover_fade,
          btn_view_result=btn_view_result,
          font=font,
          font_big=font_big,
      )
      pygame.display.flip()
      continue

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
            skill_cooldowns[sid] = cd_val
            toast_msg = activate_active_skill(
                cur_sk,
                player,
                current_room.enemies,
                projectiles,
                damage_texts,
                show_damage_numbers,
            )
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

      next_room_after_pit, player_hit_inv, pit_toast, pit_timer = handle_player_pit_collision(
          current_room,
          player,
          moving,
          dt,
          player_hit_inv,
          slashes,
          projectiles,
      )
      if pit_toast:
        toast_msg = pit_toast
        toast_timer = pit_timer
        if next_room_after_pit is not current_room:
          current_room = next_room_after_pit
          continue

      slashes, s_stop = update_slashes(
          slashes,
          current_room.enemies,
          player.pos,
          dt_sim,
          _SOUND,
          damage_texts,
          show_damage_numbers,
          ENABLE_HITSTOP,
          HITSTOP_DURATION,
      )
      projectiles, p_stop = update_projectiles(
          projectiles,
          current_room,
          player.pos,
          dt_sim,
          _SOUND,
          damage_texts,
          show_damage_numbers,
          ENABLE_HITSTOP,
          HITSTOP_DURATION,
      )
      if s_stop or p_stop:
        hitstop_timer = max(hitstop_timer, s_stop, p_stop)

      solid_obs = get_room_solid_obstacles(current_room)

      (
          exp_to_next,
          player_hit_inv,
          boss_defeat_add,
          e_stop,
          e_toast,
          e_timer,
      ) = update_enemies_and_drops(
          current_room,
          player,
          solid_obs,
          dt,
          dt_sim,
          _SOUND,
          encyclopedia,
          particles,
          exp_to_next,
          player_hit_inv,
          levelup_popup,
      )
      if boss_defeat_add:
        boss_defeat_timer = boss_defeat_add
      if e_stop:
        hitstop_timer = max(hitstop_timer, e_stop)
      if e_toast:
        toast_msg = e_toast
        toast_timer = e_timer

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

      draw_room_center_object(
          screen=screen,
          room=current_room,
          assets=_ASSETS,
          small_font=small_font,
      )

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

    draw_hud(
        screen=screen,
        player=player,
        inv_ui=inv_ui,
        assets=_ASSETS,
        font=font,
        small_font=small_font,
        q_font=q_font,
        display_hp=display_hp,
        exp_to_next=exp_to_next,
        hp_flash_timer=hp_flash_timer,
        active_skills=active_skills,
        active_skill_idx=active_skill_idx,
        skill_cooldowns=skill_cooldowns,
        toast_msg=toast_msg,
        toast_timer=toast_timer,
    )

    pygame.display.flip()


if __name__ == "__main__":
  try:
    main()
  except SystemExit:
    pass
  except Exception:
    import traceback

    traceback.print_exc()
    if sys.stdin is not None:
      input("Enterキーを押して終了...")
