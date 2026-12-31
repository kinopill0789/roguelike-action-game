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

    grid: dict[tuple[int, int], str] = {(0, 0): "entrance"}
    edges: list[tuple[tuple[int, int], tuple[int, int], str]] = []

    entrance_branches = random.randint(1, 3)
    start_dirs = random.sample(list(DIRS.keys()), entrance_branches)
    for d in start_dirs:
      dx, dy = DIRS[d]
      npos = (dx, dy)
      grid[npos] = "general"
      edges.append(((0, 0), npos, d))

    max_general = target_rooms - 2
    attempts = 0
    while len(grid) < max_general and attempts < 200:
      attempts += 1
      candidates = []
      for (gx, gy), rtype in grid.items():
        if rtype == "entrance":
          continue
        for d, (dx, dy) in DIRS.items():
          npos = (gx + dx, gy + dy)
          if npos in grid:
            continue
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

    if not placed_boss:
      return self.generate()

    general_positions = [p for p, t in grid.items() if t == "general"]
    random.shuffle(general_positions)

    rooms: dict[tuple[int, int], BaseRoom] = {}
    for pos, rtype in grid.items():
      if rtype == "entrance":
        rooms[pos] = EntranceRoom(*pos, floor_num=self.floor_num)
      elif rtype == "heal":
        rooms[pos] = HealRoom(*pos, floor_num=self.floor_num)
      elif rtype == "boss":
        rooms[pos] = BossRoom(*pos, floor_num=self.floor_num)

    for i, pos in enumerate(general_positions):
      if i == 0:
        rooms[pos] = TreasureRoom(*pos, floor_num=self.floor_num)
      else:
        r = random.random()
        if r < 0.45:
          rooms[pos] = TreasureRoom(*pos, floor_num=self.floor_num)
        elif r < 0.85:
          rooms[pos] = MonsterRoom(*pos, floor_num=self.floor_num)
        else:
          rooms[pos] = EmptyRoom(*pos, floor_num=self.floor_num)

    for p1, p2, d in edges:
      r1 = rooms[p1]
      r2 = rooms[p2]
      r1.neighbors[d] = r2
      r2.neighbors[OPPOSITE_DIR[d]] = r1

    entrance = rooms[(0, 0)]
    entrance.visited = True
    return rooms, entrance
