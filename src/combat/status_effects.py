from dataclasses import dataclass, field
import math
import random


STATUS_LABELS = {
    "burn": "火傷",
    "poison": "毒",
    "shock": "感電",
    "freeze": "凍傷",
    "instant_death": "即死",
}

STATUS_COLORS = {
    "burn": (255, 110, 50),
    "poison": (150, 235, 80),
    "shock": (255, 235, 70),
    "freeze": (110, 215, 255),
    "instant_death": (220, 60, 120),
}

EFFECT_TO_STATUS = {
    "fire_weapon": "burn",
    "poison_weapon": "poison",
    "cold_weapon": "freeze",
    "erectronic_weapon": "shock",
    "electronic_weapon": "shock",
}


def _to_float(value, default: float = 0.0) -> float:
  if value is None or value == "":
    return default
  try:
    v = float(value)
    return default if math.isnan(v) or math.isinf(v) else v
  except (TypeError, ValueError):
    return default


def parse_immune_statuses(raw) -> set[str]:
  if isinstance(raw, set):
    return {str(x).strip().lower() for x in raw if str(x).strip()}
  if isinstance(raw, (list, tuple)):
    return {str(x).strip().lower() for x in raw if str(x).strip()}
  if isinstance(raw, str):
    cleaned = raw.replace("、", ",").replace(";", ",")
    return {p.strip().lower() for p in cleaned.split(",") if p.strip()}
  return set()


@dataclass
class ActiveStatus:
  kind: str
  remaining: float
  duration: float
  tick_timer: float = 0.0
  step_index: int = 0
  power: float = 0.0
  rate: float = 0.0
  def_down: float = 0.15
  cd_mult: float = 1.2
  speed_mult: float = 0.65
  steps: list[float] = field(default_factory=list)


def poison_ratio_for_step(status: ActiveStatus) -> float:
  if status.steps:
    idx = min(max(0, status.step_index), len(status.steps) - 1)
    return max(0.0, status.steps[idx])
  base = status.power if status.power > 0 else 0.02
  rate = status.rate if status.rate > 0 else 0.02
  return base + rate * max(0, status.step_index)


def apply_status(
    statuses: dict[str, ActiveStatus],
    kind: str,
    *,
    duration: float = 4.0,
    power: float = 0.03,
    rate: float = 0.02,
    def_down: float = 0.15,
    cd_mult: float = 1.2,
    speed_mult: float = 0.65,
    steps: list[float] | None = None,
    immune_statuses: set[str] | None = None,
    is_boss: bool = False,
    instant_death_immune: bool = False,
) -> tuple[bool, str]:
  key = (kind or "").strip().lower()
  if not key:
    return False, "empty"

  immune = immune_statuses or set()
  if "all" in immune or key in immune:
    return False, "immune"

  if key == "instant_death":
    if is_boss or instant_death_immune:
      return False, "boss_immune"
    chance = max(0.0, min(1.0, _to_float(power, 0.0)))
    if random.random() < chance:
      return True, "instant_kill"
    return False, "resisted"

  dur = max(0.2, _to_float(duration, 4.0))
  pwr = max(0.0, _to_float(power, 0.0))
  rt = max(0.0, _to_float(rate, 0.0))
  step_list = [_to_float(x, 0.0) for x in (steps or [])]

  cur = statuses.get(key)
  if cur is None:
    statuses[key] = ActiveStatus(
        kind=key,
        remaining=dur,
        duration=dur,
        power=pwr,
        rate=rt,
        def_down=max(0.0, min(0.8, _to_float(def_down, 0.15))),
        cd_mult=max(1.0, _to_float(cd_mult, 1.2)),
        speed_mult=max(0.2, min(1.0, _to_float(speed_mult, 0.65))),
        steps=step_list,
    )
  else:
    cur.remaining = max(cur.remaining, dur)
    cur.duration = max(cur.duration, dur)
    cur.power = max(cur.power, pwr)
    cur.rate = max(cur.rate, rt)
    cur.def_down = max(cur.def_down, _to_float(def_down, cur.def_down))
    cur.cd_mult = max(cur.cd_mult, _to_float(cd_mult, cur.cd_mult))
    cur.speed_mult = min(cur.speed_mult, _to_float(speed_mult, cur.speed_mult))
    if step_list:
      cur.steps = step_list
  return True, "applied"


def get_status_modifiers(statuses: dict[str, ActiveStatus]) -> dict[str, float]:
  def_mult = 1.0
  cd_mult = 1.0
  speed_mult = 1.0

  burn = statuses.get("burn")
  if burn and burn.remaining > 0:
    def_mult += burn.def_down

  shock = statuses.get("shock")
  if shock and shock.remaining > 0:
    cd_mult = max(cd_mult, shock.cd_mult)

  freeze = statuses.get("freeze")
  if freeze and freeze.remaining > 0:
    speed_mult = min(speed_mult, freeze.speed_mult)

  return {
      "damage_taken_mult": def_mult,
      "cooldown_mult": cd_mult,
      "speed_mult": speed_mult,
  }


def step_statuses(
    statuses: dict[str, ActiveStatus],
    dt: float,
    max_hp: int,
    tick_interval: float = 1.0,
) -> list[tuple[str, int]]:
  if not statuses or dt <= 0:
    return []

  events: list[tuple[str, int]] = []
  expired: list[str] = []
  safe_max_hp = max(1, int(max_hp))

  for key, st in statuses.items():
    st.remaining -= dt
    st.tick_timer += dt

    while st.tick_timer >= tick_interval:
      st.tick_timer -= tick_interval
      if key == "burn":
        ratio = st.power if st.power > 0 else 0.02
        dmg = max(1, int(round(safe_max_hp * ratio)))
        events.append(("burn", dmg))
      elif key == "poison":
        ratio = poison_ratio_for_step(st)
        dmg = max(1, int(round(safe_max_hp * ratio)))
        events.append(("poison", dmg))
        st.step_index += 1
      elif key == "freeze":
        ratio = (st.power * 0.4) if st.power > 0 else 0.01
        dmg = max(1, int(round(safe_max_hp * ratio)))
        events.append(("freeze", dmg))

    if st.remaining <= 0:
      expired.append(key)

  for key in expired:
    del statuses[key]

  return events
