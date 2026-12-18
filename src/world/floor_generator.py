import random
from src.settings import DIRS, OPPOSITE_DIR
from src.world.room import (
    BaseRoom, EntranceRoom, BossRoom, HealRoom,
    TreasureRoom, MonsterRoom, EmptyRoom
)


class FloorGenerator:
  def __init__(self, floor_num: int = 1):
    self.stairs_open = False
    self.floor_num = floor_num

  def generate(self) -> tuple[dict[tuple[int, int], BaseRoom], BaseRoom]:
    target_rooms = random.randint(7, 11)

    # 1. 入口部屋を原点(0, 0)に配置
    grid: dict[tuple[int, int], str] = {(0, 0): "entrance"}
    edges: list[tuple[tuple[int, int], tuple[int, int], str]] = []

    # 入口から伸びる最初の部屋数（1〜3個）
    entrance_branches = random.randint(1, 3)
    start_dirs = random.sample(list(DIRS.keys()), entrance_branches)
    for d in start_dirs:
      dx, dy = DIRS[d]
      npos = (dx, dy)
      grid[npos] = "general"
      edges.append(((0, 0), npos, d))

    # 2. target_rooms - 2（回復＋ボス分を引いた数）まで一般部屋を木構造で拡張
    # ループ防止のため、候補マスは「既存部屋に1マスだけ隣接している空きマス」のみ
    max_general = target_rooms - 2
    attempts = 0
    while len(grid) < max_general and attempts < 200:
      attempts += 1
      candidates = []
      for (gx, gy), rtype in grid.items():
        if rtype == "entrance":
          continue  # 入口の接続数は固定済み
        for d, (dx, dy) in DIRS.items():
          npos = (gx + dx, gy + dy)
          if npos in grid:
            continue
          # 周囲の既存部屋が1つだけならループしない
          adj_count = sum(
              1 for adx, ady in DIRS.values() if (npos[0] + adx, npos[1] + ady) in grid
          )
          if adj_count == 1:
            candidates.append(((gx, gy), npos, d))

      if not candidates:
        break
      parent, child, direction = random.choice(candidates)
      grid[child] = "general"
      edges.append((parent, child, direction))

    # 3. 入口から最も遠い葉（行き止まり）の先に「回復部屋 -> ボス部屋」を直列配置
    placed_boss = False
    sorted_nodes = sorted(
        [p for p, t in grid.items() if t != "entrance"],
        key=lambda p: abs(p[0]) + abs(p[1]),
        reverse=True,
    )
    for parent in sorted_nodes:
      for d1, (dx1, dy1) in DIRS.items():
        heal_pos = (parent[0] + dx1, parent[1] + dy1)
        if heal_pos in grid:
          continue
        for d2, (dx2, dy2) in DIRS.items():
          boss_pos = (heal_pos[0] + dx2, heal_pos[1] + dy2)
          if boss_pos in grid or boss_pos == parent:
            continue
          # 回復部屋とボス部屋を配置
          grid[heal_pos] = "heal"
          grid[boss_pos] = "boss"
          edges.append((parent, heal_pos, d1))
          edges.append((heal_pos, boss_pos, d2))
          placed_boss = True
          break
        if placed_boss:
          break
      if placed_boss:
        break

    # もし配置できなかったら再生成（安全策）
    if not placed_boss:
      return self.generate()

    # 4. 一般部屋に 宝箱(最低1) / モンスター / 何もない を割り当て
    general_positions = [p for p, t in grid.items() if t == "general"]
    random.shuffle(general_positions)

    rooms: dict[tuple[int, int], BaseRoom] = {}
    for pos, rtype in grid.items():
      if rtype == "entrance":
        rooms[pos] = EntranceRoom(*pos)
      elif rtype == "heal":
        rooms[pos] = HealRoom(*pos)
      elif rtype == "boss":
        rooms[pos] = BossRoom(*pos)

    for i, pos in enumerate(general_positions):
      if i == 0:
        rooms[pos] = TreasureRoom(*pos)  # 最低1つは必ず宝箱部屋
      else:
        r = random.random()
        if r < 0.45:
          rooms[pos] = TreasureRoom(*pos)
        elif r < 0.85:
          rooms[pos] = MonsterRoom(*pos)
        else:
          rooms[pos] = EmptyRoom(*pos)

    # 5. 部屋同士の接続（neighbors）をセット
    for p1, p2, d in edges:
      r1 = rooms[p1]
      r2 = rooms[p2]
      r1.neighbors[d] = r2
      r2.neighbors[OPPOSITE_DIR[d]] = r1

    entrance = rooms[(0, 0)]
    entrance.visited = True
    return rooms, entrance
